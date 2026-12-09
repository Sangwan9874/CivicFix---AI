import React from 'react';
import { MapPin, Calendar, ChevronRight, ArrowRight, Lock } from 'lucide-react';
import Card from '../common/Card';
import StatusBadge from '../common/StatusBadge';
import CategoryIcon from '../icons3d/CategoryIcon';
import { formatDate } from '../../utils/formatters';
import { categoryLabel } from '../../constants/civicCategories';
import { HUMAN_REVIEW_STATUS_CONFIG, isLocked } from '../../constants/complaintStatuses';

// What happens next, in plain words, for each status.
function getNextStep(report) {
  switch (report.status) {
    case 'reported':
      return 'Waiting for an official to review it';
    case 'under_review':
      return 'An official is reviewing it';
    case 'in_progress':
      return 'Repair marked as started';
    case 'awaiting_verification':
      return 'Repair claimed: residents are checking it';
    case 'resolved':
      return 'Residents confirmed the repair';
    case 'closed':
      return 'Closed';
    default:
      return '';
  }
}

/**
 * ComplaintCard
 * One report in the dashboard grid (api-contract.md "Report object").
 */
export default function ComplaintCard({ complaint: report, onSelect }) {
  if (!report) return null;

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      onSelect?.(report);
    }
  };

  return (
    <Card
      variant="flat"
      tilt={false}
      onClick={() => onSelect?.(report)}
      onKeyDown={handleKeyDown}
      tabIndex={0}
      role="button"
      aria-label={`Open report: ${report.title}`}
      className="p-4 sm:p-5 h-full flex flex-col justify-between cursor-pointer group hover:border-border-strong hover:bg-surface-raised/50 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
    >
      <div>
        <div className="flex items-center justify-between gap-2 mb-3">
          <div className="flex items-center gap-2 min-w-0">
            <CategoryIcon category={report.category || 'other'} size={22} />
            <span className="text-xs font-medium text-muted truncate">{categoryLabel(report.category)}</span>
          </div>
          <div className="flex items-center gap-1.5 shrink-0">
            {isLocked(report) && (
              <span title="Sent for submission: editing is locked" className="text-muted">
                <Lock className="w-3.5 h-3.5" />
              </span>
            )}
            <StatusBadge status={report.status} />
          </div>
        </div>
        {report.human_review_status &&
          report.human_review_status !== 'NOT_REQUIRED' &&
          HUMAN_REVIEW_STATUS_CONFIG[report.human_review_status] && (
            <div className="mb-2.5">
              <span
                className={`inline-flex items-center px-2 py-0.5 rounded-full border text-[10.5px] font-semibold ${
                  HUMAN_REVIEW_STATUS_CONFIG[report.human_review_status].badgeClass
                }`}
              >
                {HUMAN_REVIEW_STATUS_CONFIG[report.human_review_status].label}
              </span>
            </div>
          )}

        <h3 className="text-[15px] font-semibold text-navy group-hover:text-primary transition-colors line-clamp-2 leading-snug mb-1.5">
          {report.title}
        </h3>
        <p className="text-xs text-muted line-clamp-2 leading-relaxed mb-3">{report.description}</p>

        <div className="space-y-1.5 mb-3">
          {report.location_text && (
            <div className="flex items-start gap-1.5 text-[11.5px] text-muted">
              <MapPin className="w-3.5 h-3.5 mt-0.5 shrink-0 text-muted-light" />
              <span className="line-clamp-1">{report.location_text}</span>
            </div>
          )}
          <div className="flex items-center gap-1.5 text-[11.5px] text-muted">
            <ArrowRight className="w-3 h-3 shrink-0 text-primary" />
            <span className="truncate">{getNextStep(report)}</span>
          </div>
        </div>
      </div>

      <div className="pt-3 border-t border-border/70 flex items-center justify-between text-[11.5px] text-muted mt-auto">
        <div className="flex items-center gap-1.5 tabular-nums">
          <Calendar className="w-3.5 h-3.5 text-muted-light" />
          <span>{formatDate(report.created_at)}</span>
        </div>
        <span className="inline-flex items-center gap-0.5 text-xs font-semibold text-muted group-hover:text-navy transition-colors">
          <span>View</span>
          <ChevronRight className="w-3.5 h-3.5 group-hover:translate-x-0.5 transition-transform" />
        </span>
      </div>
    </Card>
  );
}
