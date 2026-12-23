import { FolderKanban, SlidersHorizontal, X } from 'lucide-react';
import React, { useCallback, useEffect, useState } from 'react';
import { useDnaStore } from './store/dnaStore';
import { useAuthStore } from './store/authStore';
import { AppHeader } from './components/layout/AppHeader';
import { TopToolbar } from './components/layout/TopToolbar';
import { LeftSidebar } from './components/layout/LeftSidebar';
import { RightPropertiesPanel } from './components/layout/RightPropertiesPanel';
import { BottomAnalysisPanel } from './components/layout/BottomAnalysisPanel';
import { CircularMap } from './components/map/CircularMap';
import { LinearMap } from './components/map/LinearMap';
import { SequenceEditor } from './components/editor/SequenceEditor';
import { FindReplaceModal } from './components/editor/FindReplaceModal';
import { WorkspaceShell, WorkspaceModule } from './app/WorkspaceShell';
import { RegistryPage } from './modules/registry/RegistryPage';
import { ProjectsPage } from './modules/projects/ProjectsPage';
import { DashboardPage } from './modules/dashboard/DashboardPage';
import { NotebookPage } from './modules/notebook/pages/NotebookPage';
import { InventoryPage } from './modules/inventory/pages/InventoryPage';
import { WorkflowsPage } from './modules/workflows/pages/WorkflowsPage';
import { InsightsPage } from './modules/insights/pages/InsightsPage';
import { AiAssistantPage } from './modules/ai/pages/AiAssistantPage';
import { AuthGate } from './modules/notebook/components/AuthGate';
import { FeedbackModal } from './modules/feedback/components/FeedbackModal';
import { AdminFeedbackPage } from './modules/feedback/pages/AdminFeedbackPage';

function resolveInitialModule(): WorkspaceModule {
  if (typeof window === 'undefined') return 'dashboard';
  const path = window.location.pathname.replace(/\/+$/, '');
  if (path === '/admin/feedback') return 'admin_feedback';
  return 'dashboard';
}

export function App() {
  const { init, activeView, setActivePlasmidId, openSequenceRevision } = useDnaStore();
  const hydrateAuth = useAuthStore((s) => s.hydrate);
  const user = useAuthStore((s) => s.user);
  const [activeModule, setActiveModuleState] = useState<WorkspaceModule>(resolveInitialModule);
  const [feedbackOpen, setFeedbackOpen] = useState(false);
  const [studioDocsOpen, setStudioDocsOpen] = useState(false);
  const [studioPropsOpen, setStudioPropsOpen] = useState(false);

  const setActiveModule = useCallback((mod: WorkspaceModule) => {
    setActiveModuleState(mod);
    if (typeof window !== 'undefined') {
      const nextPath = mod === 'admin_feedback' ? '/admin/feedback' : '/';
      if (window.location.pathname !== nextPath) {
        window.history.pushState({}, '', nextPath);
      }
    }
  }, []);

  useEffect(() => {
    const onPopState = () => {
      setActiveModuleState(resolveInitialModule());
    };
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  // Cross-module navigation context
  const [pendingNotebookEntity, setPendingNotebookEntity] = useState<string | null>(null);
  const [pendingNotebookEntry, setPendingNotebookEntry] = useState<string | null>(null);
  const [pendingRegistryEntity, setPendingRegistryEntity] = useState<string | null>(null);
  const [pendingInventoryEntity, setPendingInventoryEntity] = useState<string | null>(null);
  const [pendingInventorySample, setPendingInventorySample] = useState<string | null>(null);
  const [pendingWorkflowRun, setPendingWorkflowRun] = useState<string | null>(null);

  useEffect(() => {
    hydrateAuth();
  }, [hydrateAuth]);

  useEffect(() => {
    if (user) {
      init();
    }
  }, [user, init]);

  const handleOpenSequenceInStudio = useCallback(
    (sequenceId: string, versionNumber?: number | null) => {
      if (versionNumber) {
        openSequenceRevision(sequenceId, versionNumber);
      } else {
        setActivePlasmidId(sequenceId);
      }
      setActiveModule('studio');
    },
    [openSequenceRevision, setActivePlasmidId]
  );

  const handleCreateExperimentForEntity = useCallback((registryId: string) => {
    setPendingNotebookEntity(registryId);
    setPendingNotebookEntry(null);
    setActiveModule('notebook');
  }, []);

  const handleOpenNotebookEntry = useCallback((entryCode: string) => {
    setPendingNotebookEntry(entryCode);
    setPendingNotebookEntity(null);
    setActiveModule('notebook');
  }, []);

  const handleOpenRegistryEntity = useCallback((registryId: string) => {
    setPendingRegistryEntity(registryId);
    setActiveModule('registry');
  }, []);

  const handleCreateSampleForEntity = useCallback((registryId: string) => {
    setPendingInventoryEntity(registryId);
    setPendingInventorySample(null);
    setActiveModule('inventory');
  }, []);

  const handleOpenSample = useCallback((sampleCode: string) => {
    setPendingInventorySample(sampleCode);
    setPendingInventoryEntity(null);
    setActiveModule('inventory');
  }, []);

  const consumeNotebookContext = useCallback(() => {
    setPendingNotebookEntity(null);
    setPendingNotebookEntry(null);
  }, []);

  const consumeRegistryContext = useCallback(() => {
    setPendingRegistryEntity(null);
  }, []);

  const handleOpenWorkflowRun = useCallback((runCode?: string) => {
    setPendingWorkflowRun(runCode || null);
    setActiveModule('workflows');
  }, []);

  const consumeWorkflowContext = useCallback(() => {
    setPendingWorkflowRun(null);
  }, []);

  const consumeInventoryContext = useCallback(() => {
    setPendingInventoryEntity(null);
    setPendingInventorySample(null);
  }, []);

  return (
    <div className="h-screen w-screen overflow-hidden">
      <AuthGate>
        <WorkspaceShell
          activeModule={activeModule}
          onSelectModule={setActiveModule}
          onOpenFeedback={() => setFeedbackOpen(true)}
        >
      {activeModule === 'dashboard' && (
        <DashboardPage onNavigate={(m) => setActiveModule(m)} />
      )}

      {activeModule === 'projects' && <ProjectsPage />}

      {activeModule === 'registry' && (
        <RegistryPage
          onOpenSequenceInStudio={handleOpenSequenceInStudio}
          onCreateExperiment={handleCreateExperimentForEntity}
          onOpenNotebookEntry={handleOpenNotebookEntry}
          onCreateSample={handleCreateSampleForEntity}
          onOpenSample={handleOpenSample}
          initialSelectedEntityId={pendingRegistryEntity}
          onConsumeInitialEntity={consumeRegistryContext}
        />
      )}

      {activeModule === 'notebook' && (
        <NotebookPage
          initialEntityId={pendingNotebookEntity}
          initialEntryCode={pendingNotebookEntry}
          onConsumeInitialContext={consumeNotebookContext}
          onOpenRegistryEntity={handleOpenRegistryEntity}
          onOpenSequenceRevision={handleOpenSequenceInStudio}
        />
      )}

      {activeModule === 'inventory' && (
        <InventoryPage
          initialRegistryEntityId={pendingInventoryEntity}
          initialSampleCode={pendingInventorySample}
          onConsumeInitialContext={consumeInventoryContext}
          onOpenRegistryEntity={handleOpenRegistryEntity}
          onOpenSequenceRevision={handleOpenSequenceInStudio}
          onOpenNotebookEntry={handleOpenNotebookEntry}
        />
      )}

      {activeModule === 'workflows' && (
        <WorkflowsPage
          initialRunCode={pendingWorkflowRun}
          onConsumeInitialRun={consumeWorkflowContext}
          onOpenRegistryEntity={handleOpenRegistryEntity}
          onOpenSequenceRevision={handleOpenSequenceInStudio}
          onOpenNotebookEntry={handleOpenNotebookEntry}
          onOpenSample={handleOpenSample}
        />
      )}

      {activeModule === 'insights' && (
        <InsightsPage
          onOpenRegistryEntity={handleOpenRegistryEntity}
          onOpenSequenceRevision={handleOpenSequenceInStudio}
          onOpenNotebookEntry={handleOpenNotebookEntry}
          onOpenSample={handleOpenSample}
          onOpenWorkflows={handleOpenWorkflowRun}
          onOpenAi={() => setActiveModule('ai')}
        />
      )}

      {activeModule === 'ai' && (
        <AiAssistantPage
          onOpenRegistryEntity={handleOpenRegistryEntity}
          onOpenSequenceRevision={handleOpenSequenceInStudio}
          onOpenNotebookEntry={handleOpenNotebookEntry}
          onOpenSample={handleOpenSample}
          onOpenWorkflows={handleOpenWorkflowRun}
        />
      )}

      {activeModule === 'admin_feedback' && <AdminFeedbackPage />}

      {activeModule === 'studio' && (
        <div className="flex h-full w-full flex-col overflow-hidden bg-white text-slate-900">
          <AppHeader
            onOpenRegistryEntity={handleOpenRegistryEntity}
            onOpenNotebookEntry={handleOpenNotebookEntry}
            onOpenSample={handleOpenSample}
            onOpenWorkflowRun={handleOpenWorkflowRun}
          />
          <TopToolbar />
          {/* Mobile / Tablet Quick Panel Toggles for DNA Studio */}
          <div className="flex shrink-0 items-center gap-2 border-b border-slate-200 bg-slate-50 px-3 py-1.5 text-xs xl:hidden">
            <button
              type="button"
              onClick={() => setStudioDocsOpen(true)}
              className="sx-btn-secondary py-1 px-2.5 text-[11px]"
            >
              <FolderKanban className="h-3.5 w-3.5 text-blue-600" />
              Documents &amp; Tracks
            </button>
            <button
              type="button"
              onClick={() => setStudioPropsOpen(true)}
              className="sx-btn-secondary py-1 px-2.5 text-[11px]"
            >
              <SlidersHorizontal className="h-3.5 w-3.5 text-blue-600" />
              Properties
            </button>
          </div>
          <div className="relative flex min-h-0 flex-1 overflow-hidden">
            <div className="hidden h-full xl:flex">
              <LeftSidebar />
            </div>
            {studioDocsOpen && (
              <div className="fixed inset-0 z-50 flex xl:hidden">
                <div
                  className="fixed inset-0 bg-slate-950/45"
                  onClick={() => setStudioDocsOpen(false)}
                />
                <div className="relative z-10 flex h-full max-w-[90vw] bg-white shadow-2xl">
                  <LeftSidebar />
                  <button
                    type="button"
                    aria-label="Close documents panel"
                    onClick={() => setStudioDocsOpen(false)}
                    className="absolute right-2 top-2 rounded-md bg-white/90 p-1 text-slate-500 shadow-sm hover:bg-slate-100 hover:text-slate-800"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>
              </div>
            )}
            <main className="relative flex min-w-0 flex-1 overflow-hidden bg-white">
              {activeView === 'circular' && <CircularMap className="h-full w-full" />}
              {activeView === 'linear' && <LinearMap className="h-full w-full" />}
              {activeView === 'sequence' && <SequenceEditor className="h-full w-full" />}
              {activeView === 'split' && (
                <div className="grid h-full w-full grid-cols-1 divide-y divide-slate-200 lg:grid-cols-2 lg:divide-x lg:divide-y-0">
                  <CircularMap className="h-full min-h-[260px] w-full" />
                  <SequenceEditor className="h-full min-h-[260px] w-full" />
                </div>
              )}
              <FindReplaceModal />
            </main>
            <div className="hidden h-full xl:flex">
              <RightPropertiesPanel />
            </div>
            {studioPropsOpen && (
              <div className="fixed inset-0 z-50 flex justify-end xl:hidden">
                <div
                  className="fixed inset-0 bg-slate-950/45"
                  onClick={() => setStudioPropsOpen(false)}
                />
                <div className="relative z-10 flex h-full max-w-[92vw] bg-white shadow-2xl">
                  <button
                    type="button"
                    aria-label="Close properties panel"
                    onClick={() => setStudioPropsOpen(false)}
                    className="absolute right-2 top-2 z-20 rounded-md bg-white/90 p-1 text-slate-500 shadow-sm hover:bg-slate-100 hover:text-slate-800"
                  >
                    <X className="h-4 w-4" />
                  </button>
                  <RightPropertiesPanel />
                </div>
              </div>
            )}
          </div>
          <BottomAnalysisPanel />
        </div>
      )}
        </WorkspaceShell>
        <FeedbackModal
          isOpen={feedbackOpen}
          currentModule={activeModule}
          onClose={() => setFeedbackOpen(false)}
        />
      </AuthGate>
    </div>
  );
}

export default App;
