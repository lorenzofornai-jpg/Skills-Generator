import { NavLink, Route, Routes } from "react-router-dom";
import { features } from "./features";

export function App() {
  return (
    <div style={{ display: "flex", minHeight: "100vh", fontFamily: "system-ui, sans-serif" }}>
      <nav style={{ width: 220, padding: 16, borderRight: "1px solid #ddd" }}>
        <h2 style={{ fontSize: 18 }}>Skills Generator</h2>
        {features.map((f) => (
          <div key={f.path} style={{ margin: "8px 0" }}>
            <NavLink to={f.path}>{f.label}</NavLink>
          </div>
        ))}
      </nav>
      <main style={{ flex: 1, padding: 24 }}>
        <Routes>
          {features.map((f) => (
            <Route key={f.path} path={f.path} element={<f.Page />} />
          ))}
          <Route path="*" element={<p>Seleziona una sezione.</p>} />
        </Routes>
      </main>
    </div>
  );
}
