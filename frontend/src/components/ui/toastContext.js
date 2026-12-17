import { createContext, useContext } from 'react';

export const ToastContext = createContext(null);

export function useToast() {
  const ctx = useContext(ToastContext);
  // Outside a provider (some unit tests) toasts are a no-op.
  return ctx ?? { show: () => {}, dismiss: () => {} };
}
