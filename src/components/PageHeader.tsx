import React from 'react';
import { ArrowRight, ChevronLeft, ChevronRight, RefreshCw } from 'lucide-react';
import type { ScreenId } from '../types';

export interface NavEntry {
  id: ScreenId;
  order: number;
  label: string;
  shortLabel: string;
  description: string;
  path: string;
}

interface PageHeaderProps {
  title: string;
  description: string;
  showBack?: boolean;
  onBack?: () => void;
  onRefresh?: () => void;
  actions?: React.ReactNode;
}

export const PageHeader: React.FC<PageHeaderProps> = ({
  title,
  description,
  showBack = true,
  onBack,
  onRefresh,
  actions,
}) => {
  return (
    <div className="border-b border-slate-800 pb-5 mb-6 flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
      <div className="min-w-0 flex-1 space-y-2">
        {showBack && onBack && (
          <div>
            <button
              type="button"
              onClick={onBack}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-300 hover:text-slate-50 bg-slate-900 border border-slate-800 hover:border-slate-700 rounded-lg transition-colors cursor-pointer min-h-[36px]"
            >
              <ArrowRight className="w-3.5 h-3.5 shrink-0" />
              <span>العودة للرئيسية</span>
            </button>
          </div>
        )}
        <h1 className="text-xl sm:text-2xl font-bold text-slate-50 leading-snug break-words">
          {title}
        </h1>
        <p className="text-xs sm:text-sm text-slate-400 leading-relaxed max-w-3xl break-words">
          {description}
        </p>
      </div>

      {(actions || onRefresh) && (
        <div className="flex flex-wrap items-center gap-2.5 shrink-0">
          {actions}
          {onRefresh && (
            <button
              type="button"
              onClick={onRefresh}
              className="inline-flex items-center justify-center gap-2 px-4 py-2 text-xs font-medium bg-slate-900 hover:bg-slate-800 text-slate-100 border border-slate-800 rounded-lg transition-colors cursor-pointer min-h-[40px]"
            >
              <RefreshCw className="w-3.5 h-3.5 shrink-0" />
              <span>تحديث الصفحة</span>
            </button>
          )}
        </div>
      )}
    </div>
  );
};

interface PageFooterNavProps {
  prev?: NavEntry;
  next?: NavEntry;
  onNavigate: (id: ScreenId) => void;
}

export const PageFooterNav: React.FC<PageFooterNavProps> = ({ prev, next, onNavigate }) => {
  if (!prev && !next) return null;
  return (
    <div className="mt-8 pt-5 border-t border-slate-800 grid grid-cols-1 sm:grid-cols-2 gap-3">
      {prev ? (
        <button
          type="button"
          onClick={() => onNavigate(prev.id)}
          className="flex items-center gap-3 px-4 py-3 bg-slate-900 hover:bg-slate-800 border border-slate-800 rounded-lg text-right transition-colors cursor-pointer min-h-[48px] min-w-0"
        >
          <ChevronRight className="w-4 h-4 text-slate-400 shrink-0" />
          <div className="min-w-0 flex-1">
            <div className="text-[11px] text-slate-400">الصفحة السابقة</div>
            <div className="text-xs font-semibold text-slate-100 truncate">{prev.shortLabel}</div>
          </div>
        </button>
      ) : (
        <div className="hidden sm:block" />
      )}

      {next ? (
        <button
          type="button"
          onClick={() => onNavigate(next.id)}
          className="flex items-center justify-between gap-3 px-4 py-3 bg-slate-900 hover:bg-slate-800 border border-slate-800 rounded-lg text-right sm:text-left transition-colors cursor-pointer min-h-[48px] min-w-0"
        >
          <div className="min-w-0 flex-1">
            <div className="text-[11px] text-slate-400">الصفحة التالية</div>
            <div className="text-xs font-semibold text-slate-100 truncate">{next.shortLabel}</div>
          </div>
          <ChevronLeft className="w-4 h-4 text-slate-400 shrink-0" />
        </button>
      ) : (
        <div className="hidden sm:block" />
      )}
    </div>
  );
};
