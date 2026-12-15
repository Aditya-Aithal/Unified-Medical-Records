import React, { useState, useEffect } from 'react';
import { Outlet, NavLink, useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { getReviewQueue, getIncomingAccessRequests } from '../api/client';
import { CWIcon } from './ChartwellUI';

export default function Layout() {
  const { user, logout, isAdmin, isHospitalAdmin, isDoctor, isPatient } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [reviewCount, setReviewCount] = useState(0);
  const [pendingAccessCount, setPendingAccessCount] = useState(0);

  useEffect(() => {
    let isMounted = true;
    if (isDoctor || isHospitalAdmin || isAdmin) {
      getReviewQueue({ threshold: 0.8, limit: 1 })
        .then((data) => {
          if (isMounted && data && typeof data.total === 'number') {
            setReviewCount(data.total);
          }
        })
        .catch(() => {});
    }
    if (isPatient || isHospitalAdmin || isAdmin) {
      getIncomingAccessRequests()
        .then((data) => {
          if (isMounted && data?.items) {
            const pending = data.items.filter((x) => x.status === 'pending').length;
            setPendingAccessCount(pending);
          }
        })
        .catch(() => {});
    }
    return () => {
      isMounted = false;
    };
  }, [isDoctor, isHospitalAdmin, isAdmin, isPatient, location.pathname]);

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  const hospitalDisplayName =
    user?.hospital_name || (isAdmin ? 'All Hospitals' : 'Unassigned Hospital');

  const navItems = isPatient
    ? [
        { to: '/my-record', label: 'My record', icon: 'patients' },
        {
          to: '/access-requests',
          label: 'Access requests',
          icon: 'inbox',
          badge: pendingAccessCount,
        },
      ]
    : [
        { to: '/patients', label: 'Patients', icon: 'patients' },
        { to: '/review-queue', label: 'Review queue', icon: 'review', badge: reviewCount },
        ...(isDoctor
          ? [{ to: '/request-access', label: 'Request access', icon: 'key' }]
          : []),
        ...(isAdmin || isHospitalAdmin
          ? [
              {
                to: '/access-requests',
                label: 'Access requests',
                icon: 'inbox',
                badge: pendingAccessCount,
              },
            ]
          : []),
        ...(isAdmin
          ? [{ to: '/hospitals', label: 'Hospitals', icon: 'hospital' }]
          : []),
        ...(isAdmin || isHospitalAdmin
          ? [
              { to: '/users', label: 'Users', icon: 'users' },
              { to: '/audit-log', label: 'Audit log', icon: 'audit' },
            ]
          : []),
      ];

  return (
    <div className="min-h-screen flex max-md:flex-col bg-paper text-ink">
      {/* Mobile Header */}
      <header className="md:hidden flex items-center justify-between bg-ink text-paper px-5 h-14 sticky top-0 z-30 border-b border-white/10">
        <span className="flex items-center gap-2.5">
          <span className="w-3.5 h-3.5 bg-signal shrink-0" />
          <span className="font-serif text-[26px] leading-none">ClarityChart</span>
        </span>
        <nav className="flex items-center gap-4" aria-label="Mobile navigation">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              aria-label={item.label}
              className={({ isActive }) =>
                isActive ? 'text-paper' : 'text-rail-t hover:text-paper'
              }
            >
              <CWIcon name={item.icon} className="w-5 h-5" />
            </NavLink>
          ))}
          <button
            type="button"
            onClick={handleLogout}
            aria-label="Sign out"
            className="text-rail-t hover:text-paper"
          >
            <CWIcon name="out" className="w-5 h-5" />
          </button>
        </nav>
      </header>

      {/* Dark Ink Sidebar Rail */}
      <aside className="max-md:hidden w-[240px] max-xl:w-[76px] shrink-0 bg-ink text-paper flex flex-col sticky top-0 h-screen py-7">
        <div className="px-7 max-xl:px-2 flex flex-col gap-3">
          <NavLink
            to={isPatient ? '/my-record' : '/patients'}
            className="flex items-center gap-3 max-xl:justify-center"
          >
            <span className="w-[18px] h-[18px] bg-signal shrink-0" />
            <span className="font-serif text-[36px] leading-none max-xl:hidden">
              ClarityChart
            </span>
          </NavLink>

          <div
            data-testid="sidebar-hospital-name"
            className="max-xl:hidden flex items-center gap-2 px-2.5 py-1.5 border border-white/15 bg-rail/60 text-rail-t text-[12px] font-mono"
            title={hospitalDisplayName}
          >
            <CWIcon name="hospital" className="w-3.5 h-3.5 text-signal" />
            <span className="truncate">{hospitalDisplayName}</span>
          </div>
        </div>

        <nav className="mt-9 flex flex-col" aria-label="Primary navigation">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                `relative flex items-center gap-3.5 px-7 max-xl:px-0 max-xl:justify-center py-3 border-l-4 transition-colors duration-150 ${
                  isActive
                    ? 'border-signal bg-rail text-paper font-semibold'
                    : 'border-ink text-rail-t hover:bg-rail hover:text-paper'
                }`
              }
            >
              <CWIcon name={item.icon} className="w-[21px] h-[21px]" />
              <span className="max-xl:hidden text-[15px] whitespace-nowrap">
                {item.label}
              </span>
              {item.badge > 0 && (
                <span
                  aria-hidden="true"
                  className="ml-auto max-xl:absolute max-xl:top-1 max-xl:right-2 bg-signal text-paper-2 font-mono text-[12px] font-semibold px-2 leading-[20px] tnum"
                >
                  {item.badge}
                </span>
              )}
            </NavLink>
          ))}
        </nav>

        <div className="mt-auto px-7 max-xl:px-2 pt-5 border-t border-white/10 space-y-2.5 max-xl:text-center">
          <p className="font-semibold text-[15px] max-xl:hidden truncate" title={user?.username}>
            {user?.username || 'User'}
          </p>
          <p
            className={`inline-block font-mono text-[11px] tracking-[.12em] uppercase px-2 py-0.5 border ${
              isAdmin
                ? 'bg-paper text-ink border-paper'
                : 'border-[#8F8878] text-rail-t'
            }`}
          >
            {user?.role || 'unknown'}
          </p>
          <button
            type="button"
            onClick={handleLogout}
            className="flex items-center gap-2 text-rail-t hover:text-paper text-[14px] max-xl:justify-center pt-1 w-full"
          >
            <CWIcon name="out" className="w-4 h-4" />
            <span className="max-xl:hidden">Sign out</span>
          </button>
        </div>
      </aside>

      {/* Main Editorial Canvas */}
      <div className="flex-1 min-w-0 flex flex-col">
        <Outlet />
      </div>
    </div>
  );
}
