import asyncio
import logging
import mimetypes
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlparse

from app.config import get_settings
from app.supabase_client import get_supabase

logger = logging.getLogger(__name__)


class DraftImageError(Exception):
    pass


def _validate_workspace_path(
    workspace_id: str, expected_workspace_id: str | None
) -> None:
    if expected_workspace_id and workspace_id != expected_workspace_id:
        raise DraftImageError("The saved image does not belong to this workspace.")


async def _download_supabase_image(object_path: str) -> bytes:
    supabase = get_supabase()
    if supabase is None:
        raise DraftImageError(
            "Private Supabase image storage is unavailable. Configure the backend "
            "service-role key or re-upload the image to local storage."
        )
    try:
        return await asyncio.to_thread(
            supabase.storage.from_("images").download,
            object_path,
        )
    except Exception as exc:
        logger.exception("Could not download a private image from Supabase Storage.")
        raise DraftImageError(
            "The saved image could not be downloaded from private Supabase Storage."
        ) from exc


async def load_draft_image(
    image_path: str,
    *,
    expected_workspace_id: str | None = None,
) -> tuple[bytes, str, str]:
    parsed = urlparse(image_path)
    filename = ""

    if parsed.scheme == "supabase":
        workspace_id = parsed.netloc
        object_parts = PurePosixPath(unquote(parsed.path)).parts
        if (
            not workspace_id
            or len(object_parts) != 2
            or object_parts[0] != "/"
            or object_parts[1] in {"", ".", ".."}
        ):
            raise DraftImageError("The saved private image path is invalid.")
        _validate_workspace_path(workspace_id, expected_workspace_id)
        filename = object_parts[1]
        image_bytes = await _download_supabase_image(f"{workspace_id}/{filename}")
    elif parsed.scheme == "https":
        settings = get_settings()
        trusted = urlparse(settings.supabase_url)
        public_prefix = "/storage/v1/object/public/images/"
        if (
            parsed.scheme != "https"
            or parsed.netloc != trusted.netloc
            or not parsed.path.startswith(public_prefix)
            or parsed.username
            or parsed.password
        ):
            raise DraftImageError("The saved image URL is not an allowed Supabase image URL.")
        object_path = unquote(parsed.path[len(public_prefix) :])
        if not object_path or ".." in PurePosixPath(object_path).parts:
            raise DraftImageError("The saved Supabase image path is invalid.")
        filename = PurePosixPath(object_path).name
        image_bytes = await _download_supabase_image(object_path)
    elif parsed.scheme == "local":
        workspace_id = parsed.netloc
        parts = PurePosixPath(unquote(parsed.path)).parts
        if (
            not workspace_id
            or len(parts) != 2
            or parts[0] != "/"
            or parts[1] in {"", ".", ".."}
        ):
            raise DraftImageError("The saved local image path is invalid.")
        _validate_workspace_path(workspace_id, expected_workspace_id)
        filename = parts[1]
        upload_root = (Path.cwd() / "data" / "uploads").resolve()
        workspace_root = (upload_root / workspace_id).resolve()
        local_path = (workspace_root / filename).resolve()
        if (
            not local_path.is_relative_to(workspace_root)
            or not local_path.is_file()
        ):
            raise DraftImageError("The saved local image file is unavailable.")
        image_bytes = await asyncio.to_thread(local_path.read_bytes)
    elif image_path.startswith("/uploads/"):
        filename = Path(image_path).name
        upload_root = (Path.cwd() / "data" / "uploads").resolve()
        local_path = (upload_root / filename).resolve()
        if not local_path.is_relative_to(upload_root) or not local_path.is_file():
            raise DraftImageError("The saved local image file is unavailable.")
        image_bytes = await asyncio.to_thread(local_path.read_bytes)
    else:
        raise DraftImageError("The saved image path is invalid.")

    content_type = mimetypes.guess_type(filename)[0] or ""
    if not content_type.startswith("image/"):
        raise DraftImageError("The saved file is not a supported image.")
    return image_bytes, filename, content_type
