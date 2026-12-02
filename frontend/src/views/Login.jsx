import React, { useState, useEffect } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [loading, setLoading] = useState(false);

  // Clear form state whenever /login is opened
  useEffect(() => {
    setUsername('');
    setPassword('');
    setShowPassword(false);
    setErrorMsg('');
  }, [location.key]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!username.trim() || !password.trim()) {
      setErrorMsg('Please enter both username and password.');
      return;
    }
    setErrorMsg('');
    setLoading(true);
    try {
      const userInfo = await login(username.trim(), password);
      setUsername('');
      setPassword('');
      if (userInfo.role === 'patient') {
        navigate('/my-record');
      } else {
        navigate('/patients');
      }
    } catch (err) {
      setErrorMsg(err.message || 'Invalid username or password.');
    } finally {
      setLoading(false);
    }
  };

  const handleQuickFill = (u, p) => {
    setUsername(u);
    setPassword(p);
    setErrorMsg('');
  };

  return (
    <div className="min-h-screen flex flex-col justify-between bg-light-background text-light-on-background font-body antialiased">
      {/* Top Brand Bar */}
      <div className="w-full border-b border-light-outline-variant bg-light-surface px-page-margin py-gutter-sm flex flex-wrap items-center justify-between gap-gutter-md">
        <div className="flex items-center gap-gutter-sm">
          <span className="material-symbols-outlined text-[20px] text-light-primary" aria-hidden="true">
            clinical_notes
          </span>
          <span className="font-headline text-title-md font-semibold text-light-on-surface">
            ClarityChart
          </span>
        </div>
        <div className="flex items-center gap-gutter-xs text-body-sm text-light-on-surface-variant">
          <span>AI-Assisted Clinical Record System</span>
        </div>
      </div>

      {/* Centered Sign-in Card */}
      <main className="flex-1 flex items-center justify-center px-page-margin py-section">
        <div className="w-full max-w-md flex flex-col gap-gutter-lg">
          <article className="bg-light-surface border border-light-outline-variant rounded-md p-gutter-xl flex flex-col gap-gutter-lg shadow-sm">
            <header className="flex flex-col gap-gutter-xs">
              <h1 className="font-headline text-headline-lg font-bold text-light-on-surface">
                Sign in to ClarityChart
              </h1>
              <p className="font-body text-body-md text-light-on-surface-variant">
                Access extracted patient timelines, lab trends, and source documents.
              </p>
            </header>

            {/* Error Message Banner */}
            {errorMsg && (
              <div
                className="rounded border border-light-error bg-light-error-container px-gutter-md py-gutter-sm flex items-start gap-gutter-sm"
                role="alert"
              >
                <span className="material-symbols-outlined text-[18px] text-light-on-error-container mt-0.5" aria-hidden="true">
                  error
                </span>
                <p className="font-label text-label-md text-light-on-error-container">{errorMsg}</p>
              </div>
            )}

            {/* Sign-in Form */}
            <form onSubmit={handleSubmit} autoComplete="off" className="flex flex-col gap-gutter-md" noValidate>
              {/* Hidden decoy inputs to absorb browser autofill without display:none */}
              <div
                aria-hidden="true"
                style={{
                  position: 'absolute',
                  left: '-9999px',
                  width: '1px',
                  height: '1px',
                  overflow: 'hidden',
                  opacity: 0,
                  pointerEvents: 'none',
                }}
              >
                <input type="text" name="fake_username" autoComplete="username" tabIndex={-1} defaultValue="" />
                <input type="password" name="fake_password" autoComplete="current-password" tabIndex={-1} defaultValue="" />
              </div>

              <label className="flex flex-col gap-gutter-xs w-full">
                <span className="font-label text-label-md text-light-on-surface font-medium">Username</span>
                <input
                  id="login-username"
                  name="clarity_username"
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="Enter username"
                  autoComplete="off"
                  required
                  className="w-full rounded border border-light-outline-variant bg-light-surface px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface placeholder:text-light-outline focus:border-light-primary focus:ring-1 focus:ring-light-primary"
                />
              </label>

              <label className="flex flex-col gap-gutter-xs w-full">
                <span className="font-label text-label-md text-light-on-surface font-medium">Password</span>
                <div className="relative flex items-center">
                  <span className="material-symbols-outlined text-[18px] text-light-on-surface-variant absolute left-3 pointer-events-none" aria-hidden="true">
                    lock
                  </span>
                  <input
                    id="login-password"
                    name="clarity_password"
                    type={showPassword ? 'text' : 'password'}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Enter password"
                    autoComplete="new-password"
                    required
                    className="w-full rounded border border-light-outline-variant bg-light-surface pl-9 pr-10 py-gutter-sm font-body text-body-md text-light-on-surface placeholder:text-light-outline focus:border-light-primary focus:ring-1 focus:ring-light-primary"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    aria-label="Toggle password visibility"
                    className="absolute right-2.5 text-light-on-surface-variant hover:text-light-on-surface"
                  >
                    <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                      {showPassword ? 'visibility_off' : 'visibility'}
                    </span>
                  </button>
                </div>
              </label>

              <button
                type="submit"
                disabled={loading}
                className="mt-gutter-xs w-full inline-flex items-center justify-center gap-gutter-sm px-gutter-md py-gutter-sm rounded bg-light-primary text-light-on-primary font-label text-label-lg hover:bg-light-on-primary-container focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-light-primary focus-visible:ring-offset-2 transition-colors disabled:opacity-50"
              >
                {loading ? (
                  <>
                    <span className="inline-block animate-spin mr-1">⌛</span>
                    <span>Signing in...</span>
                  </>
                ) : (
                  <span>Sign in</span>
                )}
              </button>
            </form>

            {/* Quick Demo Credentials */}
            <div className="pt-gutter-md border-t border-light-outline-variant flex flex-col gap-gutter-xs">
              <span className="font-label text-label-md text-light-on-surface-variant">Demo accounts:</span>
              <div className="grid grid-cols-3 gap-gutter-sm">
                <button
                  type="button"
                  onClick={() => handleQuickFill('dr_rao', 'doctor123')}
                  className="px-gutter-sm py-gutter-xs rounded border border-light-outline-variant bg-light-surface text-light-on-surface-variant font-label text-label-md hover:bg-light-surface-container-low text-center"
                >
                  Doctor
                </button>
                <button
                  type="button"
                  onClick={() => handleQuickFill('admin', 'admin123')}
                  className="px-gutter-sm py-gutter-xs rounded border border-light-outline-variant bg-light-surface text-light-on-surface-variant font-label text-label-md hover:bg-light-surface-container-low text-center"
                >
                  Admin
                </button>
                <button
                  type="button"
                  onClick={() => handleQuickFill('patient_01', 'patient123')}
                  className="px-gutter-sm py-gutter-xs rounded border border-light-outline-variant bg-light-surface text-light-on-surface-variant font-label text-label-md hover:bg-light-surface-container-low text-center"
                >
                  Patient
                </button>
              </div>
              <div className="grid grid-cols-2 gap-gutter-sm">
                <button
                  type="button"
                  onClick={() => handleQuickFill('h_admin_a', 'hadmin123')}
                  className="px-gutter-sm py-gutter-xs rounded border border-light-outline-variant bg-light-surface text-light-on-surface-variant font-label text-label-md hover:bg-light-surface-container-low text-center"
                >
                  Hospital Admin A
                </button>
                <button
                  type="button"
                  onClick={() => handleQuickFill('dr_sen', 'doctor123')}
                  className="px-gutter-sm py-gutter-xs rounded border border-light-outline-variant bg-light-surface text-light-on-surface-variant font-label text-label-md hover:bg-light-surface-container-low text-center"
                >
                  Doctor B (dr_sen)
                </button>
              </div>
            </div>
          </article>
        </div>
      </main>

      {/* Footer Disclaimer */}
      <footer className="px-page-margin py-gutter-md text-center border-t border-light-outline-variant bg-light-surface">
        <p className="font-body text-body-sm text-light-on-surface-variant">
          Clinical record review support tool. Does not provide medical diagnoses.
        </p>
      </footer>
    </div>
  );
}
