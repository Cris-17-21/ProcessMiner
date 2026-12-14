import { Component, ElementRef, effect, input, signal, viewChild } from '@angular/core';
import cytoscape from 'cytoscape';
import { ProcessMap } from './api';

@Component({
  selector: 'pm-graph',
  template: `
    <div class="graph-frame">
      <div #canvas class="graph-canvas" aria-hidden="true"></div>
      <div class="graph-controls">
        <button type="button" aria-label="Acercar grafo" (click)="zoom(1.25)">+</button>
        <button type="button" aria-label="Alejar grafo" (click)="zoom(0.8)">−</button>
        <button type="button" aria-label="Ajustar grafo" (click)="fit()">⌗</button>
      </div>
    </div>
    @if (selection()) { <p class="graph-selection" aria-live="polite">{{selection()}}</p> }
    <details class="graph-text"><summary>Ver transiciones como texto</summary>
      <ul>@for (edge of data().edges; track $index) {
        <li>{{edge.source}} → {{edge.target}} · {{edge.frequency}} transiciones</li>
      }</ul>
    </details>
  `,
})
export class ProcessGraph {
  readonly data = input.required<ProcessMap>();
  readonly primary = input<string[]>([]);
  readonly selection = signal('');
  private readonly canvas = viewChild<ElementRef<HTMLDivElement>>('canvas');
  private graph?: cytoscape.Core;

  constructor() {
    effect(cleanup => {
      const container = this.canvas()?.nativeElement;
      if (!container) return;
      const {nodes, edges} = this.data();
      const primary = [...new Set(this.primary())];
      const secondary = nodes.filter(node => !primary.includes(node.id));
      const ids = new Map(nodes.map((node, index) => [node.id, 'n' + index]));
      const maxFrequency = edges.reduce((max, edge) => Math.max(max, edge.frequency), 1);
      const graph = cytoscape({
        container, minZoom: 0.12, maxZoom: 3, wheelSensitivity: 0.25,
        elements: [
          ...nodes.map(node => {
            const i = primary.indexOf(node.id);
            const j = secondary.indexOf(node);
            return {
              data: {...node, id: ids.get(node.id)!, label: node.id},
              position: i >= 0 ? {x: i * 182, y: 0} : {x: 92 + (j % 4) * 165, y: 118 + Math.floor(j / 4) * 88},
              classes: i < 0 ? 'secondary' : '',
            };
          }),
          ...edges.map((edge, index) => ({
            data: {...edge, id: 'e' + index, source: ids.get(edge.source)!, target: ids.get(edge.target)!,
                   width: Math.max(1.2, 4 * edge.frequency / maxFrequency)},
            classes: primary.includes(edge.source) && primary.includes(edge.target)
              && Math.abs(primary.indexOf(edge.source) - primary.indexOf(edge.target)) > 1 ? 'shortcut' : '',
          })),
        ],
        layout: {name: 'preset', padding: 39},
        style: [
          {selector: 'node', style: {
            label: 'data(label)', shape: 'round-rectangle', width: 124, height: 40,
            'background-color': '#ffffff', 'border-color': '#93cbb9', 'border-width': 1.5,
            'text-valign': 'center', 'text-halign': 'center', 'font-size': 13, 'font-weight': 600,
            color: '#174a40', 'text-wrap': 'ellipsis', 'text-max-width': '110px',
          }},
          {selector: 'node.secondary', style: {'background-color': '#fffaf0', 'border-color': '#e6bc79', color: '#735119'}},
          {selector: 'edge', style: {
            width: 'data(width)', 'curve-style': 'bezier', 'line-color': '#75a99b',
            'target-arrow-shape': 'triangle', 'target-arrow-color': '#75a99b',
            label: 'data(frequency)', 'font-size': 11, color: '#365f55',
            'text-background-color': '#f8fbf9', 'text-background-opacity': 1,
            'text-background-padding': '3px', 'text-margin-y': -7,
          }},
          {selector: 'edge.shortcut', style: {
            'curve-style': 'unbundled-bezier', 'control-point-distances': [-72], 'control-point-weights': [0.5],
          }},
          {selector: ':selected', style: {'border-color': '#087c61', 'line-color': '#087c61'}},
        ],
      });
      graph.on('tap', 'node', event => this.selection.set(
        `${event.target.data('label')} · ${event.target.data('occurrences')} eventos · ${event.target.data('caseCount')} casos`,
      ));
      graph.on('tap', 'edge', event => this.selection.set(
        `${event.target.source().data('label')} → ${event.target.target().data('label')} · ${event.target.data('frequency')} transiciones`,
      ));
      this.graph = graph;
      const observer = new ResizeObserver(() => { graph.resize(); graph.fit(undefined, 32); });
      observer.observe(container);
      cleanup(() => { observer.disconnect(); graph.destroy(); this.graph = undefined; });
    });
  }

  zoom(factor: number) {
    const graph = this.graph;
    if (graph) graph.zoom({level: graph.zoom() * factor, renderedPosition: {x: graph.width() / 2, y: graph.height() / 2}});
  }

  fit() { this.graph?.fit(undefined, 32); }
}
