import React from 'react';
import { EVALUATION_PILLAR_CONFIG } from '../../lib/qa-catalog';
import { QaWorkspaceShell } from './QaWorkspaceShell';

export const EvaluationWorkspaceView: React.FC = () => {
  return <QaWorkspaceShell config={EVALUATION_PILLAR_CONFIG} />;
};
