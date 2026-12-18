import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { fetchMe, login, logout } from './api.js';
import { ME_KEY } from './queryClient.js';

export function useMe() {
  return useQuery({
    queryKey: ME_KEY,
    queryFn: ({ signal }) => fetchMe({ signal }),
    staleTime: 60_000,
  });
}

export function hasPermission(user, permission) {
  return Boolean(user?.permissions?.includes(permission));
}

/** Drop cached data from the previous user, but keep the live "me" query so that every
 * component watching it updates (clearing it would orphan those observers). */
function resetForUser(queryClient, user) {
  queryClient.setQueryData(ME_KEY, user);
  queryClient.removeQueries({ predicate: (q) => q.queryKey[0] !== ME_KEY[0] });
}

export function useLogin() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ email, password }) => login(email, password),
    onSuccess: (user) => {
      signedOutHere = false;
      resetForUser(queryClient, user);
    },
  });
}

// After a sign-out in this tab, the home address shows the sign-in page rather than the
// public welcome page. Cleared by the next successful sign-in.
let signedOutHere = false;
export const signedOutInThisTab = () => signedOutHere;

export function useLogout() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: logout,
    onSettled: () => {
      signedOutHere = true;
      resetForUser(queryClient, null);
    },
  });
}
