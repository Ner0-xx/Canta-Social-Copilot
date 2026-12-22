from collections.abc import Generator
from pathlib import Path
from typing import Annotated

from fastapi import Depends, HTTPException, status
from sqlalchemy import create_engine, event, select, text
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker, with_loader_criteria

from app.auth import verify_jwt
from app.config import get_settings

WORKSPACE_REFERENCE_BATCH_SIZE = 500


class Base(DeclarativeBase):
    pass


def _ensure_sqlite_directory(database_url: str) -> None:
    prefix = "sqlite:///"
    if not database_url.startswith(prefix) or database_url.endswith(":memory:"):
        return

    database_path = Path(database_url.removeprefix(prefix))
    database_path.parent.mkdir(parents=True, exist_ok=True)


settings = get_settings()
_ensure_sqlite_directory(settings.database_url)

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def _apply_postgres_session_context(session: Session, connection) -> None:
    if connection.dialect.name != "postgresql":
        return
    connection.execute(
        text(
            "SELECT set_config('app.current_user_id', :user_id, true), "
            "set_config('app.current_workspace_id', :workspace_id, true), "
            "set_config('app.is_worker', :is_worker, true)"
        ),
        {
            "user_id": session.info.get("user_id", ""),
            "workspace_id": session.info.get("workspace_id", ""),
            "is_worker": "true" if session.info.get("is_worker") else "false",
        },
    )


@event.listens_for(Session, "after_begin")
def _set_postgres_session_context(session: Session, _transaction, connection) -> None:
    _apply_postgres_session_context(session, connection)


@event.listens_for(Session, "do_orm_execute")
def _scope_workspace_queries(execute_state) -> None:
    if not (execute_state.is_select or execute_state.is_update or execute_state.is_delete):
        return

    workspace_id = execute_state.session.info.get("workspace_id") or ""
    tenant_models = [
        mapper.class_
        for mapper in Base.registry.mappers
        if getattr(mapper.class_, "__workspace_scoped__", False)
    ]
    execute_state.statement = execute_state.statement.options(
        *(
            with_loader_criteria(
                model,
                lambda cls: cls.workspace_id == workspace_id,
                include_aliases=True,
            )
            for model in tenant_models
        )
    )


@event.listens_for(Session, "before_flush")
def _validate_workspace_writes(session: Session, _flush_context, _instances) -> None:
    workspace_id = session.info.get("workspace_id")
    for instance in session.new:
        if not getattr(type(instance), "__workspace_scoped__", False):
            continue
        if not workspace_id:
            raise RuntimeError("Tenant-scoped writes require an authenticated workspace.")
        if instance.workspace_id is None:
            instance.workspace_id = workspace_id
        elif instance.workspace_id != workspace_id:
            raise RuntimeError("Cannot write data owned by another workspace.")

    if workspace_id:
        for instance in session.dirty.union(session.deleted):
            if (
                getattr(type(instance), "__workspace_scoped__", False)
                and instance.workspace_id != workspace_id
            ):
                raise RuntimeError("Cannot modify data owned by another workspace.")

        references_by_target: dict[tuple[type, str], set[object]] = {}
        mappers_by_table = {
            mapper.local_table: mapper for mapper in Base.registry.mappers
        }
        for instance in session.new.union(session.dirty):
            if not getattr(type(instance), "__workspace_scoped__", False):
                continue
            mapper = sa_inspect(type(instance))
            for foreign_key in mapper.local_table.foreign_keys:
                target_mapper = mappers_by_table.get(foreign_key.column.table)
                if (
                    target_mapper is None
                    or not getattr(
                        target_mapper.class_, "__workspace_scoped__", False
                    )
                ):
                    continue
                foreign_key_value = getattr(instance, foreign_key.parent.key)
                if foreign_key_value is None:
                    continue
                reference_key = (target_mapper.class_, foreign_key.column.key)
                references_by_target.setdefault(reference_key, set()).add(
                    foreign_key_value
                )

        for (target_model, target_column_name), values in references_by_target.items():
            target_column = getattr(target_model, target_column_name)
            reference_values = list(values)
            existing_values: set[object] = set()
            for start in range(0, len(reference_values), WORKSPACE_REFERENCE_BATCH_SIZE):
                existing_values.update(
                    getattr(target, target_column_name)
                    for target in session.scalars(
                        select(target_model).where(
                            target_column.in_(
                                reference_values[
                                    start : start + WORKSPACE_REFERENCE_BATCH_SIZE
                                ]
                            )
                        )
                    )
                )
            if existing_values != values:
                raise RuntimeError(
                    "Tenant-scoped records cannot reference another workspace's data."
                )


def _user_id_from_claims(user_claims: object) -> str:
    if isinstance(user_claims, dict):
        user_id = user_claims.get("sub")
    elif isinstance(user_claims, str):
        user_id = user_claims if user_claims == "local_user" else None
    else:
        user_id = None

    if not isinstance(user_id, str) or not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user identity is missing from the access token.",
        )
    return user_id


def get_db(
    user_claims: Annotated[object, Depends(verify_jwt)],
) -> Generator[Session, None, None]:
    with SessionLocal() as session:
        from app.models import Workspace

        user_id = _user_id_from_claims(user_claims)
        session.info["user_id"] = user_id
        workspace = session.scalar(
            select(Workspace).where(Workspace.owner_user_id == user_id)
        )
        if workspace is None:
            workspace = Workspace(owner_user_id=user_id)
            session.add(workspace)
            try:
                session.commit()
            except IntegrityError:
                session.rollback()
                workspace = session.scalar(
                    select(Workspace).where(Workspace.owner_user_id == user_id)
                )
                if workspace is None:
                    raise
        session.info["workspace_id"] = workspace.id
        _apply_postgres_session_context(session, session.connection())
        yield session


def get_unscoped_db() -> Generator[Session, None, None]:
    # OAuth callbacks authenticate through the single-use state row, not a browser JWT.
    with SessionLocal() as session:
        yield session

