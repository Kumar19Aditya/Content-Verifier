import { useQuery } from '@tanstack/react-query';
import { fetchProducts } from './api.js';

export function useProducts() {
  return useQuery({ queryKey: ['products'], queryFn: ({ signal }) => fetchProducts({ signal }) });
}
