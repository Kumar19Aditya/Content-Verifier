import { QueryCache, QueryClient } from '@tanstack/react-query';
import { ApiError } from './api.js';

export const ME_KEY = ['auth', 'me'];

export function createQueryClient() {
  const queryClient = new QueryClient({
    queryCache: new QueryCache({
      // A 401 anywhere means the session ended: forget the user, which shows the login page.
      onError: (error) => {
        if (error instanceof ApiError && error.status === 401) {
          queryClient.setQueryData(ME_KEY, null);
        }
      },
    }),
    defaultOptions: {
      queries: {
        staleTime: 10_000,
        refetchOnWindowFocus: false,
        // Retry network failures and server errors, but not client errors such as 403 or 404.
        retry: (count, error) => {
          if (error instanceof ApiError && error.status >= 400 && error.status < 500) return false;
          return count < 2;
        },
      },
    },
  });
  return queryClient;
}
