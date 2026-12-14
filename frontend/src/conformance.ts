import { Component, effect, input, output, signal } from '@angular/core';
import { ButtonModule } from 'primeng/button';
import { ConformanceRule, ConformanceViolation, conformanceEvaluation, evaluateConformance, readConformance, RuleResult } from './api';

@Component({
  selector: 'pm-conformance',
  imports: [ButtonModule],
  templateUrl: './conformance.html',
})
export class Conformance {
  readonly analysisId = input.required<string>();
  readonly activities = input.required<string[]>();
  readonly openCase = output<{caseId: string; sourceOrder?: number}>();
  readonly type = signal<'required' | 'precedes'>('required');
  readonly activity = signal('');
  readonly before = signal('');
  readonly rules = signal<ConformanceRule[]>([]);
  readonly results = signal<RuleResult[] | null>(null);
  readonly busy = signal(false);
  readonly error = signal('');
  readonly selected = signal(0);

  constructor() {
    effect(() => {
      const id = this.analysisId();
      const key = this.storageKey();
      try {
        const raw = JSON.parse(sessionStorage.getItem(key) ?? '[]');
        if (Array.isArray(raw)) this.rules.set(raw.slice(0, 20));
      } catch { /* Rules can still be evaluated without browser storage. */ }
      const evaluationId = conformanceEvaluation(id);
      if (evaluationId) {
        this.busy.set(true);
        void readConformance(id, evaluationId).then(report => {
          if (report.analysisId === this.analysisId()) this.results.set(report.results);
        }).catch(() => {
          this.error.set('No se pudo recuperar la evaluación. Puedes evaluar las reglas de nuevo.');
        }).finally(() => this.busy.set(false));
      }
    });
  }

  private storageKey() { return 'processminer:rules:' + this.analysisId(); }

  private saveRules() {
    conformanceEvaluation(this.analysisId(), null);
    try { sessionStorage.setItem(this.storageKey(), JSON.stringify(this.rules())); } catch { /* Optional storage. */ }
  }

  canAdd() {
    return this.rules().length < 20 && !!this.activity()
      && (this.type() === 'required' || (!!this.before() && this.before() !== this.activity()));
  }

  add() {
    if (!this.canAdd() || this.busy()) return;
    const base = {activity: this.activity()};
    const rule: ConformanceRule = this.type() === 'required'
      ? {...base, type: 'required'}
      : {...base, type: 'precedes', before: this.before()};
    this.rules.update(rules => [...rules, rule]);
    this.saveRules();
    this.results.set(null);
    this.activity.set('');
    this.before.set('');
  }

  remove(index: number) {
    this.rules.update(rules => rules.filter((_, position) => position !== index));
    this.saveRules();
    this.results.set(null);
  }

  async evaluate() {
    if (this.busy() || !this.rules().length) return;
    const id = this.analysisId();
    this.busy.set(true);
    this.error.set('');
    this.results.set(null);
    this.selected.set(0);
    try {
      const result = await evaluateConformance(id, this.rules());
      if (this.analysisId() === result.analysisId) {
        this.results.set(result.results);
        if (result.evaluationId) conformanceEvaluation(id, result.evaluationId);
      }
    } catch (error) {
      this.error.set(error instanceof Error ? error.message : 'No se pudieron evaluar las reglas.');
    } finally {
      this.busy.set(false);
    }
  }

  label(rule: ConformanceRule) {
    return rule.type === 'required' ? rule.activity + ' obligatoria' : rule.before + ' antes de ' + rule.activity;
  }

  explanation(violation: ConformanceViolation) {
    return violation.reason === 'missingActivity'
      ? 'Falta ' + violation.activity + ' en la secuencia.'
      : violation.activity + ' ocurrió sin una actividad ' + violation.before + ' anterior.';
  }
}
