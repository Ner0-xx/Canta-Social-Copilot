import { createContext, useContext } from 'react';
import type { Session, User } from '@supabase/supabase-js';

interface AuthContextType {
  session: Session | null;
  user: User | null;
  requiresPasswordSetup: boolean;
  inviteError: string | null;
  signOut: () => Promise<void>;
  completePasswordSetup: () => void;
}

export const AuthContext = createContext<AuthContextType>({
  session: null,
  user: null,
  requiresPasswordSetup: false,
  inviteError: null,
  signOut: async () => {},
  completePasswordSetup: () => {},
});

export const useAuth = () => useContext(AuthContext);