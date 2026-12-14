import { Component, input, output, signal } from '@angular/core';
import { ButtonModule } from 'primeng/button';
import { askCopilot, CopilotReply } from './api';

@Component({
  selector: 'pm-copilot',
  imports: [ButtonModule],
  template: `
    <section class="panel copilot" aria-labelledby="copilot-title">
      <div class="panel-head"><div><h2 id="copilot-title">Copiloto de procesos</h2>
        <p>Haz una pregunta sobre este análisis.</p></div><span class="badge">Amazon Nova Lite</span>
      </div>
      <form (submit)="$event.preventDefault(); ask(question())">
        <label for="copilot-question">Pregunta</label>
        <div class="copilot-form">
          <input #box id="copilot-question" maxlength="500" [value]="question()"
                 placeholder="¿Cuántas compras repitieron una actividad?" (input)="question.set(box.value)">
          <button pButton class="primary-button" type="submit" [disabled]="busy() || !question().trim()">Preguntar</button>
        </div>
        <button type="button" class="text-button" [disabled]="busy()" (click)="ask(example)">Probar pregunta de retrabajo</button>
      </form>
      @if (busy()) { <p class="notice" role="status">Consultando el análisis…</p> }
      @if (error()) { <p class="notice error" role="alert">{{error()}}</p> }
      @if (reply(); as result) {
        <div class="copilot-reply" aria-live="polite">
          <p>{{result.answer}}</p>
          <div class="copilot-evidence">
            @for (evidence of result.evidence; track $index) {
              @if (evidence.kind === 'case') {
                <button type="button" class="text-button" (click)="openCase.emit(evidence)">Ver caso {{evidence.label}} ↗</button>
              } @else {
                <a class="text-button" [href]="'#' + evidence.section">{{evidence.label}} ↗</a>
              }
            }
          </div>
        </div>
      }
    </section>
  `,
})
export class Copilot {
  readonly analysisId = input.required<string>();
  readonly openCase = output<{caseId: string; sourceOrder?: number}>();
  readonly question = signal('');
  readonly busy = signal(false);
  readonly reply = signal<CopilotReply | null>(null);
  readonly error = signal('');
  readonly example = '¿Cuántas compras repitieron una actividad y qué caso lo demuestra?';

  async ask(question: string) {
    if (this.busy() || !question.trim()) return;
    const analysisId = this.analysisId();
    this.question.set(question);
    this.busy.set(true);
    this.reply.set(null);
    this.error.set('');
    try {
      const result = await askCopilot(analysisId, question.trim());
      if (result.analysisId === this.analysisId()) this.reply.set(result);
    } catch (error) {
      if (analysisId === this.analysisId()) {
        this.error.set(error instanceof Error ? error.message : 'No se pudo consultar el copiloto.');
      }
    } finally {
      this.busy.set(false);
    }
  }
}
