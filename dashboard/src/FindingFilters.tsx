import type { FindingFilters as Filters } from './reviews';
import { emptyFindingFilters } from './reviews';

export function FindingFilters({ value, onChange, label = 'Finding filters' }: { value: Filters; onChange: (value: Filters) => void; label?: string }) {
  return <fieldset className="finding-filters"><legend>{label}</legend>
    <label>Finding severity<select value={value.severity} onChange={event => onChange({ ...value, severity: event.target.value })}><option value="">All severities</option><option>warning</option><option>info</option></select></label>
    <label>Finding category<select value={value.category} onChange={event => onChange({ ...value, category: event.target.value })}><option value="">All categories</option>{['correctness','security','performance','maintainability'].map(item => <option key={item}>{item}</option>)}</select></label>
    <label>Finding rule<select value={value.rule} onChange={event => onChange({ ...value, rule: event.target.value })}><option value="">All rules</option><option>PY001</option><option>LLM001</option></select></label>
    <label>Finding path contains<input maxLength={256} value={value.path} onChange={event => onChange({ ...value, path: event.target.value })} /></label>
    <button type="button" onClick={() => onChange({ ...emptyFindingFilters })}>Clear finding filters</button>
  </fieldset>;
}
