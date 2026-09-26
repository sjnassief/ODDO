/** @odoo-module **/
/**
 * A thin, declarative wrapper around Chart.js.
 *
 * The dashboard draws a dozen charts. Wiring each one to Chart.js by hand
 * would duplicate the canvas lifecycle — create on mount, destroy on unmount,
 * rebuild on data change — and leaking a single chart instance keeps its
 * animation loop and resize listener alive for the life of the session.
 */

import { Component, onWillStart, onWillUnmount, useEffect, useRef } from "@odoo/owl";
import { loadBundle } from "@web/core/assets";
import { CB_PALETTE, formatValue } from "./format";

export class CbChart extends Component {
    static template = "cb_analytics.Chart";
    static props = {
        type: { type: String },              // line | bar | doughnut | horizontalBar
        labels: { type: Array },
        datasets: { type: Array },
        // Formatter key applied to axis ticks and tooltips.
        unit: { type: String, optional: true },
        height: { type: Number, optional: true },
        stacked: { type: Boolean, optional: true },
        legend: { type: Boolean, optional: true },
        currency: { type: Object, optional: true },
    };
    static defaultProps = { unit: "currency", height: 260, stacked: false, legend: true };

    setup() {
        this.canvasRef = useRef("canvas");
        this.chart = null;

        // Chart.js is a lazy bundle in `web`, not part of assets_backend, so
        // it must be pulled in before the first render that needs it.
        onWillStart(() => loadBundle("web.chartjs_lib"));

        useEffect(
            () => {
                this.render_();
                return () => this.destroy_();
            },
            () => [this.props.type, this.props.labels, this.props.datasets]
        );

        onWillUnmount(() => this.destroy_());
    }

    destroy_() {
        if (this.chart) {
            this.chart.destroy();
            this.chart = null;
        }
    }

    format(value) {
        return formatValue(value, this.props.unit, this.props.currency);
    }

    render_() {
        this.destroy_();
        const canvas = this.canvasRef.el;
        if (!canvas || typeof Chart === "undefined") {
            return;
        }

        const horizontal = this.props.type === "horizontalBar";
        const type = horizontal ? "bar" : this.props.type;
        const datasets = this.props.datasets.map((ds, index) =>
            this.buildDataset(ds, index, type)
        );

        this.chart = new Chart(canvas, {
            type,
            data: { labels: this.props.labels, datasets },
            options: this.buildOptions(type, horizontal),
        });
    }

    buildDataset(ds, index, type) {
        const color = ds.color || CB_PALETTE[index % CB_PALETTE.length];
        const base = {
            label: ds.label,
            data: ds.data,
            borderColor: color,
            borderWidth: type === "line" ? 2 : 0,
            // `false` and `undefined` mean different things to Chart.js here,
            // so the flag is normalised rather than passed through.
            borderDash: ds.dashed ? [5, 4] : undefined,
        };
        if (type === "doughnut") {
            // One colour per slice, not per dataset.
            return {
                ...base,
                backgroundColor: ds.data.map(
                    (_v, i) => CB_PALETTE[i % CB_PALETTE.length]
                ),
                borderColor: "#ffffff",
                borderWidth: 2,
            };
        }
        if (type === "line") {
            return {
                ...base,
                backgroundColor: this.gradient(color),
                fill: ds.fill !== false,
                tension: 0.35,
                pointRadius: 0,
                pointHoverRadius: 4,
                pointBackgroundColor: color,
            };
        }
        return { ...base, backgroundColor: color, borderRadius: 4, maxBarThickness: 42 };
    }

    /** Vertical fade under a line, so overlapping series stay readable. */
    gradient(color) {
        const canvas = this.canvasRef.el;
        if (!canvas) {
            return color;
        }
        const ctx = canvas.getContext("2d");
        const grad = ctx.createLinearGradient(0, 0, 0, this.props.height);
        grad.addColorStop(0, color + "44");
        grad.addColorStop(1, color + "05");
        return grad;
    }

    buildOptions(type, horizontal) {
        const fmt = (value) => this.format(value);
        const options = {
            responsive: true,
            maintainAspectRatio: false,
            interaction: { mode: "index", intersect: false },
            plugins: {
                legend: {
                    display: this.props.legend && type !== "doughnut"
                        ? this.props.datasets.length > 1
                        : this.props.legend,
                    position: type === "doughnut" ? "right" : "top",
                    align: "end",
                    labels: { usePointStyle: true, boxWidth: 8, padding: 14 },
                },
                tooltip: {
                    backgroundColor: "#002244",
                    padding: 10,
                    cornerRadius: 6,
                    displayColors: type !== "line",
                    callbacks: {
                        label: (item) => {
                            const label = item.dataset.label || item.label || "";
                            const raw = type === "doughnut" ? item.parsed : item.parsed.y;
                            const value = horizontal ? item.parsed.x : raw;
                            return `${label}${label ? ": " : ""}${fmt(value)}`;
                        },
                    },
                },
            },
        };

        if (type === "doughnut") {
            options.cutout = "62%";
            return options;
        }

        const valueAxis = {
            beginAtZero: true,
            stacked: this.props.stacked,
            grid: { color: "rgba(0, 34, 68, 0.06)", drawBorder: false },
            ticks: { callback: fmt, maxTicksLimit: 6, font: { size: 11 } },
        };
        const labelAxis = {
            stacked: this.props.stacked,
            grid: { display: false, drawBorder: false },
            ticks: { maxRotation: 0, autoSkipPadding: 12, font: { size: 11 } },
        };

        options.indexAxis = horizontal ? "y" : "x";
        options.scales = horizontal
            ? { x: valueAxis, y: labelAxis }
            : { x: labelAxis, y: valueAxis };
        return options;
    }
}
