import React, { useState, useEffect } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { CWIcon } from '../components/ChartwellUI';

const TICKER_FILES = [
  'CBC_0110.pdf',
  'Discharge_Summary_StMarys.pdf',
  'Rx_Metformin_scan.png',
  'LabReport_0110.pdf',
  'Referral_Letter_scan.jpg',
  'Lipid_0110.pdf',
  'HbA1c_Report.pdf',
  'CBC_0116.pdf',
];

const DEMO_ACCOUNTS = [
  { label: 'Doctor', user: 'dr_rao', pass: 'doctor123', meta: 'dr_rao · Hospital A' },
  { label: 'Admin', user: 'admin', pass: 'admin123', meta: 'admin · All hospitals' },
  { label: 'Patient', user: 'patient_01', pass: 'patient123', meta: 'patient_01 · Own record' },
  { label: 'Hospital Admin A', user: 'h_admin_a', pass: 'hadmin123', meta: 'h_admin_a · Hospital A' },
  { label: 'Doctor B (dr_sen)', user: 'dr_sen', pass: 'doctor123', meta: 'dr_sen · Hospital B', span2: true },
];

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [loading, setLoading] = useState(false);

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
    <div className="min-h-screen grid lg:grid-cols-[1.15fr_1fr] bg-paper text-ink antialiased">
      {/* Left Editorial Hero Panel */}
      <section className="relative bg-ink text-paper overflow-hidden hidden lg:flex flex-col justify-between p-12 xl:p-16">
        <div className="flex items-center gap-3 reveal" style={{ '--i': 0 }}>
          <span className="w-[18px] h-[18px] bg-signal" />
          <span className="font-serif text-[40px] leading-none">ClarityChart</span>
        </div>

        <div>
          <p className="font-mono text-label uppercase text-rail-t/70 reveal" style={{ '--i': 1 }}>
            Hemoglobin · 10 Jan 2026
          </p>
          <div className="flex items-baseline gap-4 reveal" style={{ '--i': 2 }}>
            <span className="font-serif text-[clamp(140px,16vw,240px)] leading-[.78] tnum">
              12.1
            </span>
            <span className="font-mono text-[22px] text-rail-t/80">g/dL</span>
          </div>

          <svg
            viewBox="0 0 640 96"
            className="w-full max-w-[640px] mt-10 reveal"
            style={{ '--i': 3 }}
            role="img"
            aria-label="Reference-range ruler illustration"
          >
            <rect x="170" y="52" width="330" height="26" fill="#0F6B5C" fillOpacity=".45" />
            <line x1="0" y1="78" x2="640" y2="78" stroke="#F4EFE6" strokeWidth="2" />
            <line
              x1="1"
              y1="68"
              x2="640"
              y2="68"
              stroke="#F4EFE6"
              strokeOpacity=".6"
              strokeWidth="10"
              strokeDasharray="2 14"
            />
            <line x1="110" y1="26" x2="110" y2="78" stroke="#CF3410" strokeWidth="3" />
            <line x1="110" y1="78" x2="170" y2="78" stroke="#CF3410" strokeWidth="3" />
            <circle cx="110" cy="26" r="8" fill="#CF3410" />
            <circle cx="188" cy="52" r="8" fill="#16140F" stroke="#F4EFE6" strokeWidth="3" />
            <text
              x="124"
              y="30"
              fontFamily="JetBrains Mono, monospace"
              fontSize="14"
              fill="#F4EFE6"
              fillOpacity=".8"
            >
              11.4 low
            </text>
            <text
              x="170"
              y="96"
              fontFamily="JetBrains Mono, monospace"
              fontSize="13"
              fill="#F4EFE6"
              fillOpacity=".6"
            >
              12.0
            </text>
            <text
              x="474"
              y="96"
              fontFamily="JetBrains Mono, monospace"
              fontSize="13"
              fill="#F4EFE6"
              fillOpacity=".6"
            >
              15.5
            </text>
          </svg>
        </div>

        <div className="space-y-6 reveal" style={{ '--i': 4 }}>
          <p className="font-serif italic text-[34px] leading-[1.1] max-w-[520px]">
            Scattered documents in.
            <br />
            One record you can check, out.
          </p>
          <div className="overflow-hidden -mx-12 xl:-mx-16">
            <div className="drift flex gap-3">
              {[...TICKER_FILES, ...TICKER_FILES].map((name, i) => (
                <span
                  key={`${name}-${i}`}
                  className="font-mono text-[13px] text-rail-t/80 border border-white/15 px-3 py-1.5 whitespace-nowrap"
                >
                  {name}
                </span>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* Right Sign-in Panel */}
      <section className="flex flex-col justify-between px-8 md:px-20 pt-10 pb-14 bg-paper">
        <div className="lg:hidden flex items-center gap-3">
          <span className="w-[18px] h-[18px] bg-signal" />
          <span className="font-serif text-[36px] leading-none">ClarityChart</span>
        </div>

        <form
          onSubmit={handleSubmit}
          autoComplete="off"
          className="max-w-[420px] w-full my-auto space-y-8 reveal"
          style={{ '--i': 2 }}
          noValidate
        >
          <div>
            <p className="font-mono text-label uppercase text-signal-ink">Sign in</p>
            <h1 className="font-serif text-[52px] leading-[1] mt-3">
              Welcome back to the record.
            </h1>
          </div>

          {errorMsg && (
            <div
              className="flex items-start gap-3 border-l-4 border-signal bg-signal-wash px-4 py-3 text-signal-ink fadein"
              role="alert"
            >
              <CWIcon name="alert" className="w-5 h-5 mt-0.5" />
              <div>
                <p className="font-semibold">Sign-in failed</p>
                <p className="text-[13px] leading-[18px]">{errorMsg}</p>
              </div>
            </div>
          )}

          {/* Hidden decoy inputs to absorb browser autofill */}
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

          <label className="block">
            <span className="font-mono text-label uppercase text-ink-3">Username</span>
            <input
              id="login-username"
              name="clarity_username"
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="dr_rao"
              autoComplete="off"
              required
              className={`mt-1 w-full bg-transparent border-0 border-b-2 ${
                errorMsg ? 'border-signal' : 'border-ink'
              } py-2.5 text-[22px] placeholder:text-rule-2 focus:outline-none focus:border-b-4 focus:border-signal focus:pb-[9px]`}
            />
          </label>

          <label className="block">
            <span className="font-mono text-label uppercase text-ink-3">Password</span>
            <div className="relative">
              <input
                id="login-password"
                name="clarity_password"
                type={showPassword ? 'text' : 'password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                autoComplete="new-password"
                required
                className={`mt-1 w-full bg-transparent border-0 border-b-2 ${
                  errorMsg ? 'border-signal' : 'border-ink'
                } py-2.5 pr-16 text-[22px] placeholder:text-rule-2 focus:outline-none focus:border-b-4 focus:border-signal focus:pb-[9px]`}
              />
              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
                aria-pressed={showPassword}
                aria-label={showPassword ? 'Hide password' : 'Show password'}
                className="absolute right-0 top-1/2 -translate-y-1/2 mt-0.5 px-1 font-mono text-[12px] text-ink-2 hover:text-ink underline underline-offset-4 decoration-rule-2"
              >
                {showPassword ? 'Hide' : 'Show'}
              </button>
            </div>
          </label>

          <div className="flex items-center justify-between gap-4">
            <button
              type="submit"
              disabled={loading}
              className="inline-flex items-center justify-center gap-2 border-2 border-signal bg-signal text-paper-2 rounded font-semibold text-[15px] leading-5 px-6 py-2.5 hover:bg-signal-ink hover:border-signal-ink active:translate-y-px transition-colors duration-150 disabled:opacity-50"
            >
              {loading ? 'Signing in...' : 'Sign in'}
            </button>
            <span className="text-ink-3 text-[13px] flex items-center gap-2">
              press{' '}
              <kbd className="font-mono text-[11px] leading-4 px-1.5 border border-rule-2 text-ink-2 bg-paper-2">
                Enter
              </kbd>
            </span>
          </div>

          <div className="border-t border-rule pt-5">
            <p className="font-mono text-label uppercase text-ink-3">Demo accounts</p>
            <div className="mt-3 grid grid-cols-2 max-[420px]:grid-cols-1 gap-2">
              {DEMO_ACCOUNTS.map((acc) => (
                <button
                  key={acc.user}
                  type="button"
                  onClick={() => handleQuickFill(acc.user, acc.pass)}
                  className={`text-left border bg-paper-2 px-3 py-2.5 transition-colors duration-150 ${
                    username === acc.user ? 'border-ink' : 'border-rule-2 hover:border-ink'
                  } ${acc.span2 ? 'col-span-2 max-[420px]:col-span-1' : ''}`}
                >
                  <span className="block font-semibold text-[14px] leading-5">
                    {acc.label}
                  </span>
                  <span className="block font-mono text-[12px] text-ink-3">{acc.meta}</span>
                </button>
              ))}
            </div>
          </div>
        </form>

        <p className="text-[12px] leading-[18px] text-ink-3 max-w-[420px] mt-8">
          <b className="text-ink-2">Clinical record review support tool.</b> ClarityChart organises
          and summarises documents already in the record. Does not provide medical diagnoses.
        </p>
      </section>
    </div>
  );
}
