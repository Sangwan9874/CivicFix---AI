import React, { useCallback, useEffect, useState } from 'react';
import { MapPinned, MapPin, ThumbsUp, UserRound, History } from 'lucide-react';
import DashboardLayout from '../../components/layout/DashboardLayout';
import RefreshButton from '../../components/ui/RefreshButton';
import EmptyState from '../../components/common/EmptyState';
import LoadingState from '../../components/common/LoadingState';
import StatusBadge from '../../components/common/StatusBadge';
import CategoryIcon from '../../components/icons3d/CategoryIcon';
import EvidencePhoto from '../../components/reports/EvidencePhoto';
import HomeLocationCard from '../../components/reports/HomeLocationCard';
import { Section, ErrorBox, NoteBox, btnPrimary, btnSecondary } from '../../components/reports/ui';
import { useToast } from '../../context/ToastContext';
import { errorText } from '../../services/apiClient';
import { fetchCurrentUser } from '../../services/authService';
import { listNearby, fetchNearbyPhoto, addSupport, removeSupport } from '../../services/nearbyService';
import { ROLES } from '../../constants/roles';
import { categoryLabel } from '../../constants/civicCategories';
import { STATUS_CONFIG } from '../../constants/complaintStatuses';
import { formatDate } from '../../utils/formatters';

/**
 * NearbyIssueCard
 * One shared report in the limited view (api-contract.md section 12): no
 * owner ID, drafts or notes; the name only if the reporter chose to show it.
 */
function NearbyIssueCard({ item, onToggleSupport, busy }) {
  return (
    <div id={`nearby-${item.report_id}`} className="scroll-mt-24">
      <Section>
        <div className="space-y-3">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              <CategoryIcon category={item.category || 'other'} size={26} />
              <div className="min-w-0">
                <h3 className="text-sm font-bold text-navy">{item.title}</h3>
                <p className="text-[11px] text-muted">
                  {categoryLabel(item.category)} · {item.distance_km} km from your home
                </p>
              </div>
            </div>
            <StatusBadge status={item.status} />
          </div>

          <p className="text-xs text-navy leading-relaxed whitespace-pre-wrap">{item.description}</p>
          <div className="space-y-1 text-xs text-muted">
            {item.location_text && (
              <p className="flex items-start gap-1.5">
                <MapPin className="w-3.5 h-3.5 mt-px shrink-0" /> {item.location_text}
              </p>
            )}
            <p className="flex items-center gap-1.5">
              <UserRound className="w-3.5 h-3.5 shrink-0" />
              Reported by {item.reporter_name || 'an anonymous resident'} on {formatDate(item.created_at)}
            </p>
          </div>

          {item.photos.length > 0 && (
            <div className="grid grid-cols-3 sm:grid-cols-5 gap-2">
              {item.photos.map((photo) => (
                <EvidencePhoto
                  key={photo.id}
                  load={() => fetchNearbyPhoto(item.report_id, photo.id)}
                  alt={photo.description || 'Photo of the problem'}
                  className="w-full aspect-square rounded-lg"
                />
              ))}
            </div>
          )}

          {/* Status changes with dates only; notes stay private. */}
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] text-muted">
            <History className="w-3.5 h-3.5" />
            {item.status_history.map((step, i) => (
              <span key={`${step.status}-${step.at}`} className="tabular-nums">
                {i > 0 && '→ '}
                <span className="font-semibold text-navy">{STATUS_CONFIG[step.status]?.label || step.status}</span>{' '}
                {formatDate(step.at)}
              </span>
            ))}
          </div>

          <div className="pt-3 border-t border-border flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs text-muted">
              {item.support_count === 0
                ? 'Nobody else has confirmed this yet.'
                : `${item.support_count} resident${item.support_count === 1 ? '' : 's'} see${item.support_count === 1 ? 's' : ''} this too.`}
            </span>
            <button
              type="button"
              className={item.my_support ? btnSecondary : btnPrimary}
              onClick={() => onToggleSupport(item)}
              disabled={busy}
              aria-pressed={item.my_support}
            >
              <ThumbsUp className="w-3.5 h-3.5" />
              {item.my_support ? 'You see this too (undo)' : 'Me too'}
            </button>
          </div>
        </div>
      </Section>
    </div>
  );
}

export default function NearbyPage() {
  const { showToast } = useToast();
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null); // { code, message }
  const [busyId, setBusyId] = useState('');

  const load = useCallback(async () => {
    const res = await listNearby();
    if (res.ok) {
      setItems(res.data.items);
      setError(null);
    } else {
      setItems([]);
      setError({ code: res.error.code, message: errorText(res.error) });
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    // Refresh the saved home location first, so the map uses the latest one.
    fetchCurrentUser().finally(load);
  }, [load]);

  // "Me too" on/off. The answer has the new count, so only this card changes.
  const toggleSupport = async (item) => {
    setBusyId(item.report_id);
    const res = item.my_support ? await removeSupport(item.report_id) : await addSupport(item.report_id);
    setBusyId('');
    if (res.ok) {
      setItems((prev) => prev.map((it) => (it.report_id === item.report_id ? { ...it, ...res.data } : it)));
    } else {
      showToast({ type: 'error', title: 'Not saved', message: errorText(res.error) });
      load();
    }
  };

  const needsHome = error?.code === 'HOME_LOCATION_REQUIRED';

  return (
    <DashboardLayout
      activeRole={ROLES.CITIZEN}
      title="Nearby issues"
      subtitle="Problems your neighbours shared, within 2 km of your home."
      primaryAction={<RefreshButton onClick={load} isRefreshing={loading} />}
    >
      <div className="space-y-5">
        <HomeLocationCard onSaved={() => fetchCurrentUser().finally(load)} />

        <NoteBox tone="info">
          Reports appear here only when their reporter shares them. Press "Me too" if you see the same problem: officials
          see how many residents are affected, but not who.
        </NoteBox>

        {!needsHome && <ErrorBox>{error?.message}</ErrorBox>}

        {loading ? (
          <LoadingState message="Loading nearby issues..." cardsCount={2} />
        ) : needsHome ? (
          <EmptyState
            title="Save your home location first"
            description="Place the pin on your home above. Then you'll see issues your neighbours shared within 2 km."
            icon={MapPinned}
          />
        ) : !error && items.length === 0 ? (
          <EmptyState
            title="No shared issues near you"
            description="Nobody within 2 km of your home has shared a report yet. Your own reports are under My reports."
            icon={MapPinned}
          />
        ) : (
          <div className="space-y-4">
            {items.map((item) => (
              <NearbyIssueCard
                key={item.report_id}
                item={item}
                busy={busyId === item.report_id}
                onToggleSupport={toggleSupport}
              />
            ))}
          </div>
        )}
      </div>
    </DashboardLayout>
  );
}
