// Two pages, chosen by the address (no router library needed):
//   /        the applicant chat
//   /staff   the staff review queue, which needs the reviewer key
// Nothing on the applicant page links to the staff page.

import { useEffect, useState } from "react";
import { api } from "./api";
import { AccountMenu } from "./components/Account";
import { ChatView } from "./components/ChatView";
import { Header } from "./components/Header";
import { ReviewerView } from "./components/ReviewerView";
import { ToastProvider } from "./components/Toast";

const isStaffPage = () => window.location.pathname.replace(/\/+$/, "") === "/staff";

export function App() {
  return <ToastProvider>{isStaffPage() ? <StaffPage /> : <ApplicantPage />}</ToastProvider>;
}

function ApplicantPage() {
  // undefined while checking the session cookie, null for a guest.
  const [username, setUsername] = useState<string | null | undefined>(undefined);
  const [chatKey, setChatKey] = useState(0);

  useEffect(() => {
    api
      .me()
      .then((me) => setUsername(me.username))
      .catch(() => setUsername(null)); // API down: the chat itself will say so
  }, []);

  const restartChat = () => setChatKey((key) => key + 1);

  return (
    <div className="shell">
      <Header title="Admissions Assistant" subtitle="AASTMT admissions questions · student project">
        {username !== undefined && (
          <AccountMenu
            username={username}
            onChange={(name) => {
              setUsername(name);
              restartChat();
            }}
            onHistoryDeleted={restartChat}
          />
        )}
      </Header>
      <main className="content view-chat">
        {username !== undefined && <ChatView key={`${username ?? "guest"}-${chatKey}`} username={username} />}
      </main>
    </div>
  );
}

function StaffPage() {
  return (
    <div className="shell shell-staff">
      <Header title="Staff review" subtitle="Admissions Assistant · questions waiting for a staff member">
        <a className="topbar-link" href="/" target="_blank" rel="noreferrer">
          Open applicant chat ↗
        </a>
      </Header>
      <main className="content">
        <ReviewerView />
      </main>
    </div>
  );
}
