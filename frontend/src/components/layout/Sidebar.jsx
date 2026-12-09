import React from 'react';
import { NavLink, useLocation, useNavigate } from 'react-router-dom';
import { motion, useReducedMotion } from 'framer-motion';
import { LogOut, X } from 'lucide-react';
import { ROLES, ROLE_LABELS } from '../../constants/roles';
import { signOutUser } from '../../services/authService';
import { useCurrentUser } from '../../hooks/useCurrentUser';
import { useToast } from '../../context/ToastContext';
import RefreshButton from '../ui/RefreshButton';
import CivicLogo3D from '../CivicLogo3D';

/**
 * Sidebar
 * Persistent responsive sidebar inspired by the uploaded Tesla Reports & Shopeers dashboards.
 * Features animated active item indicator using framer-motion layoutId.
 */
export default function Sidebar({ activeRole, onCloseMobile }) {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const { showToast } = useToast();
  // Redraws after a name change on the profile page.
  const user = useCurrentUser() || {};
  const shouldReduceMotion = useReducedMotion();

  const handleSignOut = () => {
    signOutUser();
    showToast({
      type: 'info',
      title: 'Signed out',
      message: 'You have been signed out of CivicFix AI.',
    });
    navigate('/login');
  };

  // Role-specific navigation items
  const navItemsByRole = {
    [ROLES.CITIZEN]: [
      {
        section: 'Citizen',
        items: [
          {
            to: '/citizen/dashboard',
            label: 'My reports',
            iconSrc: 'https://img.icons8.com/?size=100&id=mETKjGErm6nY&format=png&color=000000',
            matchPaths: ['/citizen/reports/'],
          },
          { to: '/citizen/nearby', label: 'Nearby issues', iconSrc: '/images/location-pin-icon.png' },
          { to: '/citizen/verifications', label: 'Verify repairs', iconSrc: 'https://img.icons8.com/?size=100&id=119035&format=png&color=000000' },
          { to: '/citizen/report', label: 'Report new issue', iconSrc: 'https://img.icons8.com/?size=100&id=Z2KRaTPsIv6p&format=png&color=000000', isHighlight: true, end: true },
        ],
      },
    ],
    [ROLES.OFFICIAL]: [
      {
        section: 'Official',
        items: [
          {
            to: '/official/dashboard',
            label: 'Reports queue',
            iconSrc: 'https://img.icons8.com/?size=100&id=mETKjGErm6nY&format=png&color=000000',
            matchPaths: ['/official/reports/'],
          },
          { to: '/official/human-review', label: 'Human Review', iconSrc: 'https://img.icons8.com/?size=100&id=119035&format=png&color=000000' },
        ],
      },
    ],
    [ROLES.ADMIN]: [
      {
        section: 'Admin',
        items: [{ to: '/admin', label: 'Official accounts', iconSrc: '/images/officials-role-icon.png' }],
      },
    ],
  };

  // Every role also gets its own profile page.
  const navSections = [
    ...(navItemsByRole[activeRole] || navItemsByRole[ROLES.CITIZEN]),
    {
      section: 'Account',
      items: [
        {
          to: '/profile',
          label: 'Profile settings',
          iconSrc: 'https://img.icons8.com/?size=100&id=kKbr4InOzd5n&format=png&color=000000',
        },
      ],
    },
  ];

  return (
    <aside className="w-full lg:w-64 bg-white/40 dark:bg-[#0F1623]/40 backdrop-blur-md border-r lg:border border-border/70 rounded-r-2xl lg:rounded-2xl shadow-[0_12px_40px_-15px_rgba(24,26,32,0.06)] dark:shadow-[0_16px_44px_rgba(0,0,0,0.3)] flex flex-col justify-between h-full select-none transition-colors overflow-hidden">
      {/* Brand Header */}
      <div className="flex-1 min-h-0 flex flex-col">
        <div className="px-5 flex items-center justify-between gap-2 pt-[env(safe-area-inset-top)] min-h-[calc(4rem+env(safe-area-inset-top))] h-[calc(4rem+env(safe-area-inset-top))] shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <CivicLogo3D size="md" animated={true} interactive={true} className="!w-9 !h-9 shrink-0" />
            <div className="flex flex-col text-left min-w-0">
              <span className="text-base font-extrabold tracking-tight text-navy flex items-center gap-1.5">
                CivicFix AI
              </span>
              <span className="text-[10.5px] font-semibold text-emerald-800 dark:text-emerald-300 uppercase tracking-wider">
                {activeRole === ROLES.ADMIN
                  ? 'Admin'
                  : activeRole === ROLES.OFFICIAL
                    ? 'Official Workspace'
                    : 'Citizen Portal'}
              </span>
            </div>
          </div>
          {onCloseMobile && (
            <button
              type="button"
              onClick={onCloseMobile}
              aria-label="Close navigation menu"
              className="lg:hidden p-1.5 rounded-lg border border-border bg-surface-canvas text-muted hover:text-navy transition-colors shrink-0"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>

        {/* Navigation Sections */}
        <nav className="p-3 space-y-6 flex-1 overflow-y-auto" aria-label="Main Navigation">
          {navSections.map((sec, secIdx) => (
            <div key={secIdx}>
              {sec.section && (
                <div className="px-3 mb-2 text-[10.5px] font-bold text-muted uppercase tracking-wider">
                  {sec.section}
                </div>
              )}
              <div className="space-y-1">
                {sec.items.map((item) => {
                  const Icon = item.icon;
                  const extraActive = Boolean(
                    item.matchPaths?.some((prefix) => pathname.startsWith(prefix))
                  );
                  return (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      end={Boolean(item.end)}
                      onClick={() => onCloseMobile && onCloseMobile()}
                      className={({ isActive: navActive }) => {
                        const isActive = navActive || extraActive;
                        return `relative flex items-center justify-between px-3 py-2.5 rounded-xl text-xs font-semibold transition-all group ${
                          isActive
                            ? 'text-white font-bold'
                            : item.isHighlight
                            ? 'bg-primary/10 text-emerald-800 dark:text-emerald-300 hover:bg-primary/20 border border-primary/30'
                            : 'text-muted hover:text-navy hover:bg-surface-canvas'
                        }`;
                      }}
                    >
                      {({ isActive: navActive }) => {
                        const isActive = navActive || extraActive;
                        return (
                        <>
                          {/* Animated active indicator pill */}
                          {isActive && (
                            <motion.div
                              layoutId={shouldReduceMotion ? undefined : 'activeSidebarIndicator'}
                              className="absolute inset-0 bg-emerald-700 rounded-xl z-0 shadow-2xs"
                              transition={{ type: 'spring', damping: 28, stiffness: 350 }}
                            />
                          )}

                          <div className="relative z-10 flex items-center gap-2.5 min-w-0 flex-1">
                            {item.iconSrc ? (
                              <img
                                src={item.iconSrc}
                                alt=""
                                loading="lazy"
                                decoding="async"
                                className="w-5 h-5 object-contain shrink-0"
                              />
                            ) : (
                              <Icon
                                className={`w-4 h-4 shrink-0 transition-colors ${
                                  isActive
                                    ? 'text-white'
                                    : item.isHighlight
                                    ? 'text-primary'
                                    : 'text-muted group-hover:text-navy'
                                }`}
                              />
                            )}
                            <span className="truncate text-xs" title={item.label}>
                              {item.label}
                            </span>
                          </div>

                          {item.badge && (
                            <span
                              className={`relative z-10 text-[10px] font-bold px-1.5 py-0.5 rounded-full tabular-nums shrink-0 ml-1.5 ${
                                isActive
                                  ? 'bg-emerald-800 text-white'
                                  : 'bg-border/70 text-navy'
                              }`}
                            >
                              {item.badge}
                            </span>
                          )}
                        </>
                        );
                      }}
                    </NavLink>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>
      </div>

      {/* User Profile & Sign Out Footer */}
      <div className="p-3 pb-[max(env(safe-area-inset-bottom),0.75rem)] border-t border-border/60">
        <NavLink
          to="/profile"
          onClick={onCloseMobile}
          title="Profile settings"
          className="flex items-center justify-between px-1.5 py-2 rounded-xl mb-2 hover:bg-surface-canvas/70 transition-colors focus-visible:ring-2 focus-visible:ring-primary focus-visible:outline-none"
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-8 h-8 rounded-full bg-primary/15 text-primary font-bold text-xs flex items-center justify-center shrink-0 border border-primary/30">
              {user.name ? user.name.charAt(0) : 'U'}
            </div>
            <div className="min-w-0">
              <div className="text-xs font-bold text-navy truncate">{user.name || 'User'}</div>
              <div className="text-[10.5px] text-muted truncate">{user.email}</div>
            </div>
          </div>
          <span className="text-[9.5px] font-bold uppercase tracking-wider px-1.5 py-0.5 rounded bg-primary/10 text-emerald-800 dark:text-emerald-300 border border-primary/20 shrink-0">
            {ROLE_LABELS[activeRole] || activeRole}
          </span>
        </NavLink>

        <RefreshButton
          onClick={handleSignOut}
          label="Sign Out"
          variant="signout"
          className="w-full"
          icon={<LogOut className="w-4 h-4 shrink-0" strokeWidth={2.25} />}
        />
      </div>
    </aside>
  );
}
