import { ErrorBoundary } from "./components/ErrorBoundary";
import { Orders } from "./pages/Orders";
import { Suppliers } from "./pages/Suppliers";

export function App() {
  return (
    <ErrorBoundary>
      <Orders />
      <Suppliers />
    </ErrorBoundary>
  );
}
