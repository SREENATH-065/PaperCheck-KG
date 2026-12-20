import React from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { TopNav } from "./components/TopNav";
import { AppProvider } from "./context/AppContext";
import { GraphExplorerPage } from "./pages/GraphExplorerPage";
import { QueryLabPage } from "./pages/QueryLabPage";
import { SettingsPage } from "./pages/SettingsPage";
import { UploadPage } from "./pages/UploadPage";
import { VerificationQueuePage } from "./pages/VerificationQueuePage";

export const App: React.FC = () => {
  return (
    <AppProvider>
      <BrowserRouter>
        <div className="min-h-screen flex flex-col" style={{ background: "var(--bg)", color: "var(--text-primary)" }}>
          <TopNav />
          <div className="flex-1">
            <Routes>
              <Route path="/" element={<UploadPage />} />
              <Route path="/graph" element={<GraphExplorerPage />} />
              <Route path="/review" element={<VerificationQueuePage />} />
              <Route path="/query" element={<QueryLabPage />} />
              <Route path="/settings" element={<SettingsPage />} />
            </Routes>
          </div>
        </div>
      </BrowserRouter>
    </AppProvider>
  );
};

export default App;
