import type { Order } from "./types";

async function apiGet<T>(path: string): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) {
    throw new Error(`GET ${path} failed with ${response.status}`);
  }
  return (await response.json()) as T;
}

export async function fetchOrders(): Promise<Order[]> {
  return apiGet<Order[]>("/orders");
}
