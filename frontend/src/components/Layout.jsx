import React, { useState, useEffect } from 'react';
import { Outlet, NavLink, useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { getReviewQueue } from '../api/client';

export default function Layout() {
  const { user, logout, isAdmin, isHospitalAdmin, isDoctor, isPatient } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [reviewCount, setReviewCount] = useState(0);

  useEffect(() => {
    // Fetch review queue count if doctor, hospital_admin, or admin
    if (isDoctor || isHospitalAdmin || isAdmin) {
      let isMounted = true;
      getReviewQueue({ threshold: 0.8, limit: 1 })
        .then((data) => {
          if (isMounted && data && typeof data.total === 'number') {
            setReviewCount(data.total);
          }
        })
        .catch(() => {
          // silently ignore background badge fetch error
        });
      return () => {
        isMounted = false;
      };
    }
  }, [isDoctor, isHospitalAdmin, isAdmin, location.pathname]);

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  const hospitalDisplayName = user?.hospital_name || (isAdmin ? 'All Hospitals' : 'Unassigned Hospital');

  return (
    <div className="min-h-screen flex bg-light-background text-light-on-background">
      {/* Sidebar Shell */}
      <aside className="w-64 shrink-0 bg-light-surface border-r border-light-outline-variant flex flex-col justify-between min-h-screen sticky top-0 h-screen">
        <div className="flex flex-col gap-gutter-lg py-gutter-lg">
          {/* Brand header + Hospital Badge */}
          <div className="px-gutter-lg flex flex-col gap-1">
            <div className="flex items-center gap-gutter-sm">
              <span className="material-symbols-outlined text-[24px] text-light-primary" aria-hidden="true">
                clinical_notes
              </span>
              <span className="font-headline text-title-md font-semibold text-light-on-surface">
                ClarityChart
              </span>
            </div>
            <div
              data-testid="sidebar-hospital-name"
              className="flex items-center gap-1.5 px-2 py-1 mt-1 rounded bg-light-surface-container-low border border-light-outline-variant text-xs text-light-on-surface-variant"
            >
              <span className="material-symbols-outlined text-[14px] text-light-primary shrink-0" aria-hidden="true">
                local_hospital
              </span>
              <span className="font-label font-medium truncate" title={hospitalDisplayName}>
                {hospitalDisplayName}
              </span>
            </div>
          </div>

          {/* Navigation Links */}
          <nav aria-label="Primary navigation" className="flex flex-col gap-gutter-xs px-gutter-md">
            {isPatient ? (
              <>
                <NavLink
                  to="/my-record"
                  className={({ isActive }) =>
                    `flex items-center gap-gutter-sm px-gutter-md py-gutter-sm rounded font-label text-label-lg transition-colors ${
                      isActive
                        ? 'bg-light-primary-container text-light-on-primary-container font-semibold'
                        : 'text-light-on-surface-variant hover:bg-light-surface-container-low hover:text-light-on-surface'
                    }`
                  }
                >
                  <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
                    assignment_ind
                  </span>
                  <span>My record</span>
                </NavLink>

                <NavLink
                  to="/access-requests"
                  className={({ isActive }) =>
                    `flex items-center gap-gutter-sm px-gutter-md py-gutter-sm rounded font-label text-label-lg transition-colors ${
                      isActive
                        ? 'bg-light-primary-container text-light-on-primary-container font-semibold'
                        : 'text-light-on-surface-variant hover:bg-light-surface-container-low hover:text-light-on-surface'
                    }`
                  }
                >
                  <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
                    inbox
                  </span>
                  <span>Access requests</span>
                </NavLink>
              </>
            ) : (
              <>
                <NavLink
                  to="/patients"
                  className={({ isActive }) =>
                    `flex items-center gap-gutter-sm px-gutter-md py-gutter-sm rounded font-label text-label-lg transition-colors ${
                      isActive
                        ? 'bg-light-primary-container text-light-on-primary-container font-semibold'
                        : 'text-light-on-surface-variant hover:bg-light-surface-container-low hover:text-light-on-surface'
                    }`
                  }
                >
                  <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
                    group
                  </span>
                  <span>Patients</span>
                </NavLink>

                <NavLink
                  to="/review-queue"
                  className={({ isActive }) =>
                    `flex items-center justify-between px-gutter-md py-gutter-sm rounded font-label text-label-lg transition-colors ${
                      isActive
                        ? 'bg-light-primary-container text-light-on-primary-container font-semibold'
                        : 'text-light-on-surface-variant hover:bg-light-surface-container-low hover:text-light-on-surface'
                    }`
                  }
                >
                  <span className="flex items-center gap-gutter-sm">
                    <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
                      fact_check
                    </span>
                    <span>Review queue</span>
                  </span>
                  {reviewCount > 0 && (
                    <span className="px-2 py-0.5 rounded-full bg-low-container text-on-low-container font-mono text-mono-sm tabular-nums">
                      {reviewCount}
                    </span>
                  )}
                </NavLink>

                {isDoctor && (
                  <NavLink
                    to="/request-access"
                    className={({ isActive }) =>
                      `flex items-center gap-gutter-sm px-gutter-md py-gutter-sm rounded font-label text-label-lg transition-colors ${
                        isActive
                          ? 'bg-light-primary-container text-light-on-primary-container font-semibold'
                          : 'text-light-on-surface-variant hover:bg-light-surface-container-low hover:text-light-on-surface'
                      }`
                    }
                  >
                    <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
                      share
                    </span>
                    <span>Request access</span>
                  </NavLink>
                )}

                {(isAdmin || isHospitalAdmin) && (
                  <NavLink
                    to="/access-requests"
                    className={({ isActive }) =>
                      `flex items-center gap-gutter-sm px-gutter-md py-gutter-sm rounded font-label text-label-lg transition-colors ${
                        isActive
                          ? 'bg-light-primary-container text-light-on-primary-container font-semibold'
                          : 'text-light-on-surface-variant hover:bg-light-surface-container-low hover:text-light-on-surface'
                      }`
                    }
                  >
                    <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
                      inbox
                    </span>
                    <span>Access requests</span>
                  </NavLink>
                )}

                {isAdmin && (
                  <NavLink
                    to="/hospitals"
                    className={({ isActive }) =>
                      `flex items-center gap-gutter-sm px-gutter-md py-gutter-sm rounded font-label text-label-lg transition-colors ${
                        isActive
                          ? 'bg-light-primary-container text-light-on-primary-container font-semibold'
                          : 'text-light-on-surface-variant hover:bg-light-surface-container-low hover:text-light-on-surface'
                      }`
                    }
                  >
                    <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
                      domain
                    </span>
                    <span>Hospitals</span>
                  </NavLink>
                )}

                {(isAdmin || isHospitalAdmin) && (
                  <>
                    <NavLink
                      to="/users"
                      className={({ isActive }) =>
                        `flex items-center gap-gutter-sm px-gutter-md py-gutter-sm rounded font-label text-label-lg transition-colors ${
                          isActive
                            ? 'bg-light-primary-container text-light-on-primary-container font-semibold'
                            : 'text-light-on-surface-variant hover:bg-light-surface-container-low hover:text-light-on-surface'
                        }`
                      }
                    >
                      <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
                        manage_accounts
                      </span>
                      <span>Users</span>
                    </NavLink>

                    <NavLink
                      to="/audit-log"
                      className={({ isActive }) =>
                        `flex items-center gap-gutter-sm px-gutter-md py-gutter-sm rounded font-label text-label-lg transition-colors ${
                          isActive
                            ? 'bg-light-primary-container text-light-on-primary-container font-semibold'
                            : 'text-light-on-surface-variant hover:bg-light-surface-container-low hover:text-light-on-surface'
                        }`
                      }
                    >
                      <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
                        receipt_long
                      </span>
                      <span>Audit log</span>
                    </NavLink>
                  </>
                )}
              </>
            )}
          </nav>
        </div>

        {/* User Identity and Sign Out */}
        <div className="p-gutter-md border-t border-light-outline-variant flex items-center justify-between gap-gutter-sm bg-light-surface">
          <div className="flex flex-col overflow-hidden">
            <span className="font-label text-label-md text-light-on-surface font-medium truncate" title={user?.username}>
              {user?.username || 'User'}
            </span>
            <span className="font-mono text-mono-sm text-light-primary uppercase tracking-wider">
              {user?.role || 'unknown'}
            </span>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            className="px-gutter-sm py-1 rounded border border-light-outline-variant bg-light-surface text-light-on-surface-variant hover:bg-light-surface-container-low font-label text-label-md transition-colors"
          >
            Sign out
          </button>
        </div>
      </aside>

      {/* Main Page Area */}
      <div className="flex-1 min-w-0 overflow-auto">
        <Outlet />
      </div>
    </div>
  );
}
