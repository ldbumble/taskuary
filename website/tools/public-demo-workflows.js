import { caseStudies } from '../src/demoCaseStudies.js';

export const demoPath = '/demo/';
export const workflowPath = (slug) => `${demoPath}workflows/${slug}/`;

// The mobile reader and desktop workspace use the same requests and deliverables.
// The step lists describe what happens in the recorded turns.
export const publicWorkflows = [
  [801, 'agent-trends-forecast', [
    'Find primary sources on parallel research, longer coding runs and standard tool access.',
    'Challenge the forecast with conflicting-source and ambiguous-request scenarios.',
    'Rank the pilots and define a measurable stop rule for the first one.',
  ]],
  [805, 'grid-batteries-email-brief', [
    'Read the incoming briefing request and check the figures against EIA’s generator inventory.',
    'Calculate the increase and separate operating capacity from planned projects.',
    'Build a briefing chart and draft a reply on the original thread for review.',
  ]],
  [802, 'global-temperature-chart', [
    'Read the annual NASA GISTEMP figures and use the 1951–1980 baseline.',
    'Plot the full series and mark the record year.',
    'Compare the first and last five years to put the final year in context.',
  ]],
  [803, 'read-only-mcp-pilot', [
    'Map the path from a question to an answer with sources.',
    'Decide where search and direct reads must enforce the caller’s permissions.',
    'Write an engineering handoff with acceptance checks for allowed, restricted and missing results.',
  ]],
  [806, 'node-upgrade-plan', [
    'Compare supported Node release lines and select an upgrade target.',
    'Identify what to check first if the migration fails.',
    'Set rollout gates for CI, staging and canary and define when to roll back.',
  ]],
].map(([id, slug, steps]) => {
  const study = caseStudies.find((item) => item.id === id);
  if (!study) throw new Error(`Missing public demo case study ${id}`);
  return { ...study, slug, steps };
});
