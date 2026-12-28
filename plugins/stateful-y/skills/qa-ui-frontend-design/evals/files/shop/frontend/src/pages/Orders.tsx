import { useEffect, useState } from "react";
import { fetchOrders } from "../api/client";
import type { Order } from "../api/types";

export function Orders() {
  const [orders, setOrders] = useState<Order[]>([]);
  useEffect(() => {
    fetchOrders().then(setOrders);
  }, []);
  return <ul>{orders.map((order) => <li key={order.id}>{order.total}</li>)}</ul>;
}
