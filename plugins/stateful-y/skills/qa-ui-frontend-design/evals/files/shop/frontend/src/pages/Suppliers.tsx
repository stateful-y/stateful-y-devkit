import axios from "axios";
import { useEffect, useState } from "react";
import type { Supplier } from "../api/types";

export function Suppliers() {
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  useEffect(() => {
    axios.get<Supplier[]>("/suppliers").then((response) => setSuppliers(response.data));
  }, []);
  return <ul>{suppliers.map((supplier) => <li key={supplier.name}>{supplier.leadDays}</li>)}</ul>;
}
