import React from 'react';
import { Circle } from 'lucide-react';
import { EVENT_LABELS } from '../../constants/complaintStatuses';
import { formatDate } from '../../utils/formatters';

const EVENT_ICON_SRCS = {
  report_created: 'https://img.icons8.com/?size=100&id=80820&format=png&color=000000',
  report_updated: 'https://img.icons8.com/?size=100&id=nnukf2baG2vC&format=png&color=000000',
  report_status_changed: 'https://img.icons8.com/?size=100&id=107170&format=png&color=000000',
  ai_analysis_completed: 'https://img.icons8.com/?size=100&id=ETVUfl0Ylh1p&format=png&color=000000',
  ai_analysis_failed: '/images/alert-priority-icon.png',
  draft_created: 'https://img.icons8.com/?size=100&id=nnukf2baG2vC&format=png&color=000000',
  draft_edited: 'https://img.icons8.com/?size=100&id=nnukf2baG2vC&format=png&color=000000',
  draft_approved: 'https://img.icons8.com/?size=100&id=119035&format=png&color=000000',
  approval_invalidated: '/images/alert-priority-icon.png',
  evidence_added: 'https://img.icons8.com/?size=100&id=wUqJRyU3Sxwa&format=png&color=000000',
  verification_vote_recorded: '/images/citizens-role-icon.png',
  submission_requested: 'https://img.icons8.com/?size=100&id=40318&format=png&color=000000',
  submission_confirmed: 'https://img.icons8.com/?size=100&id=40318&format=png&color=000000',
  submission_failed: '/images/alert-priority-icon.png',
  submission_unknown: '/images/alert-priority-icon.png',
};

const EVENT_ICONS = {};

/**
 * ComplaintTimeline
 * The report's event history from GET /reports/{id}/events, oldest first.
 * Each event already has a readable `description` from the backend.
 */
export default function ComplaintTimeline({ events = [] }) {
  if (events.length === 0) {
    return <p className="text-xs text-muted">No history yet.</p>;
  }

  return (
    <ol className="relative space-y-4">
      {events.map((event, idx) => {
        const iconSrc = EVENT_ICON_SRCS[event.event_type];
        const Icon = EVENT_ICONS[event.event_type] || Circle;
        const isLast = idx === events.length - 1;
        return (
          <li key={event.id} className="relative flex gap-3">
            {!isLast && <span className="absolute left-[13px] top-7 bottom-[-16px] w-px bg-border" aria-hidden="true" />}
            <span
              className={`relative z-10 w-7 h-7 rounded-full flex items-center justify-center border shrink-0 ${
                isLast ? 'bg-primary text-white border-primary' : 'bg-surface text-primary border-border'
              }`}
            >
              {iconSrc ? (
                <img src={iconSrc} alt="" loading="lazy" decoding="async" className="w-4 h-4 object-contain" />
              ) : (
                <Icon className="w-3.5 h-3.5" />
              )}
            </span>
            <div className="min-w-0 pb-1">
              <div className="flex flex-wrap items-baseline gap-x-2">
                <span className="text-xs font-bold text-navy">
                  {EVENT_LABELS[event.event_type] || event.event_type}
                </span>
                <span className="text-[10.5px] text-muted tabular-nums">{formatDate(event.created_at)}</span>
              </div>
              <p className="text-xs text-muted leading-relaxed break-words">{event.description}</p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
