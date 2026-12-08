import { useEffect, useState } from 'react';
import type { ReactNode } from 'react';
import type { Session, User } from '@supabase/supabase-js';
import { supabase } from '../lib/supabase';
import { AuthContext } from './auth-context';

const INVITE_PASSWORD_SETUP_KEY = 'canta.invite-password-setup-user';
type InviteVerificationResult = Awaited<ReturnType<typeof supabase.auth.verifyOtp>>;

let pendingInviteVerification: {
  tokenHash: string;
  promise: Promise<InviteVerificationResult>;
} | null = null;

function verifyInviteToken(tokenHash: string): Promise<InviteVerificationResult> {
  if (pendingInviteVerification?.tokenHash === tokenHash) {
    return pendingInviteVerification.promise;
  }

  const promise = supabase.auth.verifyOtp({ token_hash: tokenHash, type: 'invite' });
  pendingInviteVerification = { tokenHash, promise };
  return promise;
}

function updateInviteUrl(passwordSetup: boolean) {
  const url = new URL(window.location.href);
  url.searchParams.delete('token_hash');
  url.searchParams.delete('type');
  if (passwordSetup) {
    url.searchParams.set('setup_password', '1');
  } else {
    url.searchParams.delete('setup_password');
  }
  window.history.replaceState({}, '', `${url.pathname}${url.search}${url.hash}`);
}

export const AuthProvider = ({ children }: { children: ReactNode }) => {
  const [session, setSession] = useState<Session | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [requiresPasswordSetup, setRequiresPasswordSetup] = useState(false);
  const [inviteError, setInviteError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const params = new URLSearchParams(window.location.search);
    const tokenHash = params.get('token_hash');
    const isInviteLink = params.get('type') === 'invite' && Boolean(tokenHash);
    const isPasswordSetupLink = params.get('setup_password') === '1';

    const applySession = (nextSession: Session | null) => {
      if (!active) return;
      setSession(nextSession);
      setUser(nextSession?.user ?? null);
      const needsPassword = Boolean(
        nextSession &&
          localStorage.getItem(INVITE_PASSWORD_SETUP_KEY) === nextSession.user.id,
      );
      if (nextSession) setInviteError(null);
      setRequiresPasswordSetup(needsPassword);
    };

    const { data: { subscription } } = supabase.auth.onAuthStateChange((_event, session) => {
      applySession(session);
    });

    if (isInviteLink && tokenHash) {
      void verifyInviteToken(tokenHash)
        .then(({ data, error }) => {
          if (error) throw error;
          if (!data.session || !data.user) {
            throw new Error('The invitation did not create an authenticated session.');
          }
          if (!active) return;
          localStorage.setItem(INVITE_PASSWORD_SETUP_KEY, data.user.id);
          updateInviteUrl(true);
          applySession(data.session);
        })
        .catch((error: unknown) => {
          if (!active) return;
          updateInviteUrl(false);
          setInviteError(
            error instanceof Error
              ? error.message
              : 'The invitation could not be verified. Ask the workspace owner for help.',
          );
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    } else {
      void supabase.auth.getSession()
        .then(({ data, error }) => {
          if (error) throw error;
          if (!active) return;
          if (isPasswordSetupLink && data.session) {
            localStorage.setItem(INVITE_PASSWORD_SETUP_KEY, data.session.user.id);
          }
          applySession(data.session);
          if (isPasswordSetupLink && !data.session) {
            setInviteError('Sign in through your invitation link to finish setting your password.');
          }
          setLoading(false);
        })
        .catch((error: unknown) => {
          if (!active) return;
          setInviteError(
            error instanceof Error ? error.message : 'Unable to load your sign-in session.',
          );
          setLoading(false);
        });
    }

    return () => {
      active = false;
      subscription.unsubscribe();
    };
  }, []);

  const signOut = async () => {
    await supabase.auth.signOut();
  };

  const completePasswordSetup = () => {
    localStorage.removeItem(INVITE_PASSWORD_SETUP_KEY);
    setRequiresPasswordSetup(false);
    setInviteError(null);
    updateInviteUrl(false);
  };

  if (loading) {
    return <div className="flex h-screen items-center justify-center">Loading...</div>;
  }

  return (
    <AuthContext.Provider
      value={{
        session,
        user,
        requiresPasswordSetup,
        inviteError,
        signOut,
        completePasswordSetup,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};
