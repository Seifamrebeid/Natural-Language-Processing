// Optional applicant accounts (decision D18, proposed). Guests chat as before;
// signing in saves the chat so it is there on the next visit. Only a username
// and password are asked for: no email or name.

import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { TabPanel, Tabs } from "./Tabs";
import { useToast } from "./Toast";

interface AccountMenuProps {
  username: string | null;
  onChange: (username: string | null) => void;
  onHistoryDeleted: () => void;
}

export function AccountMenu({ username, onChange, onHistoryDeleted }: AccountMenuProps) {
  const toast = useToast();
  const [dialog, setDialog] = useState(false);
  const [open, setOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const close = (event: MouseEvent) => {
      if (!menuRef.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);

  async function logout() {
    setOpen(false);
    await api.logout().catch(() => undefined);
    onChange(null);
    toast("Logged out.", "info");
  }

  async function deleteHistory() {
    setOpen(false);
    if (!window.confirm("Delete all your saved messages? This cannot be undone.")) return;
    try {
      const { deleted } = await api.deleteHistory();
      onHistoryDeleted();
      toast(`Deleted ${deleted} saved message${deleted === 1 ? "" : "s"}.`, "success");
    } catch (err) {
      toast((err as Error).message, "error");
    }
  }

  if (!username) {
    return (
      <>
        <button type="button" className="btn btn-light" onClick={() => setDialog(true)}>
          Log in
        </button>
        {dialog && (
          <AuthDialog
            onClose={() => setDialog(false)}
            onSignedIn={(name) => {
              setDialog(false);
              onChange(name);
              toast(`Signed in as ${name}. Your messages are now saved.`, "success");
            }}
          />
        )}
      </>
    );
  }

  return (
    <div className="account" ref={menuRef}>
      <button
        type="button"
        className="account-button"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
      >
        <span className="account-initial" aria-hidden="true">
          {username.charAt(0).toUpperCase()}
        </span>
        {username}
        <span aria-hidden="true">▾</span>
      </button>
      {open && (
        <div className="account-menu" role="menu">
          <p className="account-note">Your messages are saved to this account.</p>
          <button type="button" role="menuitem" onClick={deleteHistory}>
            Delete my history
          </button>
          <button type="button" role="menuitem" onClick={logout}>
            Log out
          </button>
        </div>
      )}
    </div>
  );
}

function AuthDialog({ onClose, onSignedIn }: { onClose: () => void; onSignedIn: (username: string) => void }) {
  const [mode, setMode] = useState("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const firstField = useRef<HTMLInputElement>(null);

  useEffect(() => {
    firstField.current?.focus();
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function submit() {
    setBusy(true);
    setError("");
    try {
      const result = mode === "login" ? await api.login(username, password) : await api.register(username, password);
      onSignedIn(result.username);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  const creating = mode === "register";
  return (
    <div className="overlay" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <div className="dialog" role="dialog" aria-modal="true" aria-labelledby="auth-title">
        <button type="button" className="dialog-close" aria-label="Close" onClick={onClose}>
          ×
        </button>
        <h2 id="auth-title">{creating ? "Create an account" : "Log in"}</h2>
        <p className="muted">Save your chat and see it again on your next visit. Only a username and password.</p>
        <Tabs
          items={[
            { id: "login", label: "Log in" },
            { id: "register", label: "Create account" },
          ]}
          active={mode}
          onChange={(id) => {
            setMode(id);
            setError("");
          }}
          idPrefix="auth"
        />
        <TabPanel key={mode} idPrefix="auth" id={mode}>
          <form
            className="auth-form"
            onSubmit={(event) => {
              event.preventDefault();
              submit();
            }}
          >
            <label htmlFor="auth-username">Username</label>
            <input
              id="auth-username"
              ref={firstField}
              autoComplete="username"
              value={username}
              maxLength={32}
              onChange={(e) => setUsername(e.target.value)}
            />
            <label htmlFor="auth-password">Password</label>
            <input
              id="auth-password"
              type="password"
              autoComplete={creating ? "new-password" : "current-password"}
              value={password}
              maxLength={128}
              onChange={(e) => setPassword(e.target.value)}
            />
            {creating && (
              <p className="muted small">
                3–32 letters, digits, “.”, “_” or “-”. Password of at least 8 characters. There is no password reset,
                so keep it safe. Don't use your real name.
              </p>
            )}
            {error && <p className="alert alert-error">{error}</p>}
            <button type="submit" className="btn btn-primary" disabled={busy || !username.trim() || !password}>
              {busy ? <span className="spinner" aria-label="Working" /> : creating ? "Create account" : "Log in"}
            </button>
          </form>
        </TabPanel>
      </div>
    </div>
  );
}
