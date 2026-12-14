import { Component, computed, effect, input, output, signal } from '@angular/core';
import { Bottleneck, BottleneckSort, readBottlenecks } from './api';

@Component({
  selector: 'pm-bottlenecks',
  templateUrl: './bottlenecks.html',
})
export class Bottlenecks {
  readonly analysisId = input.required<string>();
  readonly openCase = output<string>();
  readonly sort = signal<BottleneckSort>('median');
  readonly rows = signal<Bottleneck[]>([]);
  readonly selected = signal(0);
  readonly busy = signal(true);
  readonly error = signal('');
  readonly revision = signal(0);
  readonly transition = computed(() => this.rows()[this.selected()]);
  private readonly number = new Intl.NumberFormat('es-PE', {maximumFractionDigits: 2});

  constructor() {
    effect(cleanup => {
      const id = this.analysisId();
      const sort = this.sort();
      this.revision();
      let active = true;
      cleanup(() => { active = false; });
      this.busy.set(true);
      this.error.set('');
      this.rows.set([]);
      this.selected.set(0);
      void readBottlenecks(id, sort).then(result => {
        if (active) this.rows.set(result.items);
      }).catch(error => {
        if (active) this.error.set(error instanceof Error ? error.message : 'No se pudo leer el ranking.');
      }).finally(() => { if (active) this.busy.set(false); });
    });
  }

  retry() { this.revision.update(value => value + 1); }

  duration(seconds: number) {
    if (seconds < 60) return this.number.format(seconds) + ' s';
    if (seconds < 3600) return this.number.format(seconds / 60) + ' min';
    return this.number.format(seconds / 3600) + ' h';
  }
}
