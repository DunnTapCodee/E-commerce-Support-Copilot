import React from 'react';
import { TESTING_PILLAR_CONFIG } from '../../lib/qa-catalog';
import { QaWorkspaceShell } from './QaWorkspaceShell';

export const TestingWorkspaceView: React.FC = () => {
  return <QaWorkspaceShell config={TESTING_PILLAR_CONFIG} />;
};
