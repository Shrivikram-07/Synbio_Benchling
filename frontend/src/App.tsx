import React, { useEffect } from 'react';
import { useDnaStore } from './store/dnaStore';
import { AppHeader } from './components/layout/AppHeader';
import { TopToolbar } from './components/layout/TopToolbar';
import { LeftSidebar } from './components/layout/LeftSidebar';
import { RightPropertiesPanel } from './components/layout/RightPropertiesPanel';
import { BottomAnalysisPanel } from './components/layout/BottomAnalysisPanel';
import { CircularMap } from './components/map/CircularMap';
import { LinearMap } from './components/map/LinearMap';
import { SequenceEditor } from './components/editor/SequenceEditor';
import { FindReplaceModal } from './components/editor/FindReplaceModal';

export function App() {
  const { init, activeView } = useDnaStore();

  useEffect(() => {
    init();
  }, [init]);

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-white text-slate-900">
      {/* Top Application Bar */}
      <AppHeader />

      {/* Primary Toolbar */}
      <TopToolbar />

      {/* Main Workspace Area */}
      <div className="flex flex-1 overflow-hidden">
        {/* Left Documents & Layers Sidebar */}
        <LeftSidebar />

        {/* Central Visualization & Sequence Editor Workspace */}
        <main className="relative flex flex-1 overflow-hidden bg-white">
          {activeView === 'circular' && <CircularMap className="h-full w-full" />}
          {activeView === 'linear' && <LinearMap className="h-full w-full" />}
          {activeView === 'sequence' && <SequenceEditor className="h-full w-full" />}
          {activeView === 'split' && (
            <div className="grid h-full w-full grid-cols-2 divide-x divide-blue-100">
              <CircularMap className="h-full w-full" />
              <SequenceEditor className="h-full w-full" />
            </div>
          )}

          {/* Floating Find / Replace Modal */}
          <FindReplaceModal />
        </main>

        {/* Right Properties & Annotations Inspector */}
        <RightPropertiesPanel />
      </div>

      {/* Bottom Collapsible Analysis Drawer */}
      <BottomAnalysisPanel />
    </div>
  );
}

export default App;
