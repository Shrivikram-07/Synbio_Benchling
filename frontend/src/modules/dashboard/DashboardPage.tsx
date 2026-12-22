import React, { useEffect } from 'react';
import { ArrowRight, Database, Dna, FolderKanban, Building2 } from 'lucide-react';
import { useRegistryStore } from '../../store/registryStore';
import { useDnaStore } from '../../store/dnaStore';

interface DashboardPageProps {
  onNavigate: (module: 'registry' | 'projects' | 'studio' | 'insights' | 'ai') => void;
}

export const DashboardPage: React.FC<DashboardPageProps> = ({ onNavigate }) => {
  const { organizations, projects, totalEntities, loadBootstrap, fetchEntities } = useRegistryStore();
  const totalPlasmidsInDb = useDnaStore((s) => s.totalPlasmidsInDb);

  useEffect(() => {
    loadBootstrap();
    fetchEntities({ offset: 0 });
  }, [loadBootstrap, fetchEntities]);

  const metrics = [
    { label: 'Canonical DNA Sequences', value: totalPlasmidsInDb, icon: Dna, action: () => onNavigate('studio') },
    { label: 'Registered Entities', value: totalEntities, icon: Database, action: () => onNavigate('registry') },
    { label: 'Research Projects', value: projects.length, icon: FolderKanban, action: () => onNavigate('projects') },
    { label: 'Organizations', value: organizations.length, icon: Building2, action: () => onNavigate('projects') },
  ];

  const roadmap = [
    { phase: 'Phase 1', module: 'Foundation & Biological Registry', status: 'Active' },
    { phase: 'Phase 2', module: 'Electronic Lab Notebook & Protocols', status: 'Active' },
    { phase: 'Phase 3', module: 'Sample & Inventory Management', status: 'Active' },
    { phase: 'Phase 4', module: 'Research Workflow Engine', status: 'Active' },
    { phase: 'Phase 5', module: 'Scientific Insights & Grounded AI', status: 'Active' },
  ];

  return (
    <div className="flex h-full w-full flex-col overflow-auto bg-slate-50/40">
      <div className="border-b border-slate-200 bg-white px-6 py-4">
        <h1 className="text-base font-bold text-slate-900">Research Workspace</h1>
        <p className="text-xs text-slate-500">
          Live platform overview across canonical DNA records and the biological registry
        </p>
      </div>

      <div className="mx-auto w-full max-w-5xl space-y-6 px-6 py-6">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {metrics.map((m) => (
            <button
              key={m.label}
              type="button"
              onClick={m.action}
              className="group rounded-lg border border-slate-200 bg-white p-4 text-left transition-colors hover:border-blue-300"
            >
              <div className="flex items-center justify-between text-slate-500">
                <m.icon className="h-4 w-4 text-blue-600" />
                <ArrowRight className="h-3.5 w-3.5 opacity-0 transition-opacity group-hover:opacity-100" />
              </div>
              <div className="mt-3 font-mono text-2xl font-bold text-slate-900">
                {m.value.toLocaleString()}
              </div>
              <div className="mt-0.5 text-xs text-slate-500">{m.label}</div>
            </button>
          ))}
        </div>

        <section className="rounded-lg border border-slate-200 bg-white">
          <div className="border-b border-slate-200 px-4 py-3 text-xs font-bold uppercase tracking-wider text-slate-600">
            Platform Evolution Status
          </div>
          <div className="divide-y divide-slate-100 text-xs">
            {roadmap.map((item) => (
              <div key={item.phase} className="flex items-center justify-between px-4 py-2.5">
                <div className="flex items-center gap-3">
                  <span className="font-mono text-[11px] font-semibold text-slate-400">{item.phase}</span>
                  <span className="font-medium text-slate-800">{item.module}</span>
                </div>
                <span
                  className={`rounded border px-2 py-0.5 text-[10px] font-bold uppercase ${
                    item.status === 'Active'
                      ? 'border-blue-200 bg-blue-50 text-blue-700'
                      : 'border-slate-200 bg-slate-100 text-slate-500'
                  }`}
                >
                  {item.status}
                </span>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
};
