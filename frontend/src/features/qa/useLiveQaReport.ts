import { useCallback, useEffect, useState } from 'react';
import { apiClient } from '../../lib/api-client';
import { LiveEvaluationReportLike } from '../../lib/qa-catalog';

export function useLiveQaReport() {
  const [liveReport, setLiveReport] = useState<LiveEvaluationReportLike | null>(null);
  const [liveLoading, setLiveLoading] = useState(false);
  const [liveError, setLiveError] = useState<string | null>(null);
  const [isRunningSuite, setIsRunningSuite] = useState(false);

  const refreshLive = useCallback(async () => {
    setLiveLoading(true);
    setLiveError(null);
    try {
      const summary = await apiClient.getEvaluationSummary();
      setLiveReport(summary);
      if (summary?.error) {
        setLiveError(summary.error);
      }
    } catch (err) {
      setLiveError(err instanceof Error ? err.message : 'Không tải được dữ liệu /evaluation/summary');
    } finally {
      setLiveLoading(false);
    }
  }, []);

  const runLiveSuite = useCallback(async () => {
    setIsRunningSuite(true);
    setLiveError(null);
    try {
      const report = await apiClient.runLiveEvaluation();
      setLiveReport(report);
      if (report?.error) {
        setLiveError(report.error);
      }
    } catch (err) {
      setLiveError(err instanceof Error ? err.message : 'Không chạy được /evaluation/run');
    } finally {
      setIsRunningSuite(false);
    }
  }, []);

  useEffect(() => {
    refreshLive();
  }, [refreshLive]);

  return {
    liveReport,
    liveLoading,
    liveError,
    isRunningSuite,
    refreshLive,
    runLiveSuite,
  };
}
