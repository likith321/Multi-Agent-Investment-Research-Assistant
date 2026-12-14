from ui.node_info import NODE_INFO


def build_vertical_graph_html(node_states: dict, revision_count: int = 0, progress: float = 0.0) -> str:
    """Generate a responsive HTML/SVG vertical graph with enlarged text and rich CSS hover cards."""
    svg_height = 490
    svg_width = 380

    # Explicit 2D node coordinates for parallel fan-out / fan-in layout
    coords = {
        "data_gatherer": (190, 35, "1. Data Gatherer"),
        "retrieval_agent": (190, 110, "2. Read 10-K"),
        "fundamental_analyst": (65, 205, "3. Fundamentals"),
        "sentiment_analyst": (190, 205, "4. Sentiment"),
        "risk_analyst": (315, 205, "5. Risks"),
        "report_writer": (190, 305, "6. Writer"),
        "critic_agent": (190, 395, "7. Critic"),
    }

    svg_elements = []

    # Helper for line status colors
    def get_color(node_id):
        st = node_states.get(node_id, {}).get("status", "waiting")
        return "#10b981" if st in ("done", "warning") else "#374151"

    # 1. Sequential edge: Data Gatherer -> Retrieval Agent
    c_dg = get_color("data_gatherer")
    svg_elements.append(f'<line x1="190" y1="35" x2="190" y2="110" stroke="{c_dg}" stroke-width="3" />')

    # 2. Fan-Out edges: Retrieval Agent -> 3 Parallel Analysts
    c_ret = get_color("retrieval_agent")
    svg_elements.append(f'<line x1="190" y1="110" x2="65" y2="205" stroke="{c_ret}" stroke-width="2.5" />')
    svg_elements.append(f'<line x1="190" y1="110" x2="190" y2="205" stroke="{c_ret}" stroke-width="2.5" />')
    svg_elements.append(f'<line x1="190" y1="110" x2="315" y2="205" stroke="{c_ret}" stroke-width="2.5" />')
    svg_elements.append('<text x="190" y="152" fill="#9ca3af" font-size="11" font-family="sans-serif" font-weight="bold" text-anchor="middle">PARALLEL FAN-OUT</text>')

    # 3. Fan-In edges: 3 Parallel Analysts -> Report Writer
    c_fund = get_color("fundamental_analyst")
    c_sent = get_color("sentiment_analyst")
    c_risk = get_color("risk_analyst")
    svg_elements.append(f'<line x1="65" y1="205" x2="190" y2="305" stroke="{c_fund}" stroke-width="2.5" />')
    svg_elements.append(f'<line x1="190" y1="205" x2="190" y2="305" stroke="{c_sent}" stroke-width="2.5" />')
    svg_elements.append(f'<line x1="315" y1="205" x2="190" y2="305" stroke="{c_risk}" stroke-width="2.5" />')
    svg_elements.append('<text x="190" y="265" fill="#9ca3af" font-size="11" font-family="sans-serif" font-weight="bold" text-anchor="middle">JOIN</text>')

    # 4. Report Writer -> Critic Agent
    c_write = get_color("report_writer")
    svg_elements.append(f'<line x1="190" y1="305" x2="190" y2="395" stroke="{c_write}" stroke-width="3" />')

    # 5. Critic REVISE Loopback Curve (from Critic y=395 back up to Writer y=305)
    if revision_count > 0:
        curve_color = "#f59e0b"
        curve_stroke = "3"
        badge_text = f"REVISE ({revision_count}x)"
    else:
        curve_color = "#4b5563"
        curve_stroke = "2"
        badge_text = "REVISE"

    loop_path = (
        f'<path d="M 190 395 C 285 395, 285 305, 198 305" '
        f'fill="none" stroke="{curve_color}" stroke-width="{curve_stroke}" stroke-dasharray="5,5" />'
        f'<polygon points="190,305 200,300 200,310" fill="{curve_color}" />'
        f'<text x="290" y="355" fill="{curve_color}" font-size="11" font-family="sans-serif" font-weight="bold">{badge_text}</text>'
    )
    svg_elements.append(loop_path)

    hover_card_elements = []

    # 6. Render Nodes with CSS Hover Cards
    for node_id, (cx, cy, label) in coords.items():
        info = node_states.get(node_id, {})
        status = info.get("status", "waiting")
        duration = info.get("duration_s", 0.0)
        meta = NODE_INFO.get(node_id, {})
        role = meta.get("role", "Agent Node")
        reads_str = ", ".join(meta.get("reads", []))
        writes_str = ", ".join(meta.get("writes", []))

        if status == "done":
            bg_color = "#059669"
            border_color = "#34d399"
            icon = "✓"
            sub = f"{duration:.1f}s"
            status_badge = f'<span style="color: #34d399; font-weight: bold;">DONE ({duration:.1f}s)</span>'
        elif status == "running":
            bg_color = "#2563eb"
            border_color = "#60a5fa"
            icon = "●"
            sub = "Running..."
            status_badge = '<span style="color: #60a5fa; font-weight: bold;">RUNNING</span>'
        elif status == "warning":
            bg_color = "#d97706"
            border_color = "#fbbf24"
            icon = "!"
            sub = f"{duration:.1f}s"
            status_badge = f'<span style="color: #fbbf24; font-weight: bold;">WARNING ({duration:.1f}s)</span>'
        else:
            bg_color = "#1f2937"
            border_color = "#4b5563"
            icon = ""
            sub = "Wait"
            status_badge = '<span style="color: #9ca3af;">WAITING</span>'

        # Circle node
        circle = (
            f'<g class="node-group">'
            f'<circle cx="{cx}" cy="{cy}" r="18" fill="{bg_color}" stroke="{border_color}" stroke-width="2.5" />'
            f'<text x="{cx}" y="{cy+5}" fill="white" font-size="13" font-weight="bold" font-family="sans-serif" text-anchor="middle">{icon}</text>'
            f'</g>'
        )
        svg_elements.append(circle)

        # Label text underneath or beside node
        anchor = "middle" if node_id in ("fundamental_analyst", "sentiment_analyst", "risk_analyst") else "end"

        if anchor == "middle":
            label_group = (
                f'<text x="{cx}" y="{cy+30}" fill="#f9fafb" font-size="13" font-weight="bold" font-family="sans-serif" text-anchor="middle">{label}</text>'
                f'<text x="{cx}" y="{cy+44}" fill="#d1d5db" font-size="11" font-weight="600" font-family="sans-serif" text-anchor="middle">{sub}</text>'
            )
        else:
            label_group = (
                f'<text x="{cx-24}" y="{cy-1}" fill="#f9fafb" font-size="13" font-weight="bold" font-family="sans-serif" text-anchor="end">{label}</text>'
                f'<text x="{cx-24}" y="{cy+14}" fill="#d1d5db" font-size="11" font-weight="600" font-family="sans-serif" text-anchor="end">{sub}</text>'
            )
        svg_elements.append(label_group)

        # Rich HTML Hover Card positioned over (cx, cy) - NO leading line indentation so Markdown doesn't parse as <code> block
        card_html = (
            f'<div class="hover-trigger" style="left: {cx}px; top: {cy}px;">'
            f'<div class="hover-card">'
            f'<div class="hover-header">'
            f'<span class="hover-title">{label}</span>'
            f'{status_badge}'
            f'</div>'
            f'<div class="hover-role">{role}</div>'
            f'<div class="hover-meta">'
            f'<div><b>Reads:</b> <code>{reads_str}</code></div>'
            f'<div><b>Writes:</b> <code>{writes_str}</code></div>'
            f'</div>'
            f'</div>'
            f'</div>'
        )
        hover_card_elements.append(card_html)

    pct = int(progress * 100)

    html = (
        f'<style>'
        f'.graph-wrapper {{ position: relative; background-color: #111827; border: 1px solid #374151; border-radius: 12px; padding: 16px; font-family: system-ui, -apple-system, sans-serif; overflow: visible; }}'
        f'.hover-trigger {{ position: absolute; transform: translate(-50%, -50%); width: 44px; height: 44px; border-radius: 50%; cursor: pointer; z-index: 20; }}'
        f'.hover-card {{ visibility: hidden; opacity: 0; position: absolute; bottom: 120%; left: 50%; transform: translateX(-50%) translateY(8px); width: 260px; background: rgba(17, 24, 39, 0.96); border: 1px solid #4b5563; border-radius: 10px; padding: 12px 14px; box-shadow: 0 12px 30px -5px rgba(0, 0, 0, 0.6), 0 8px 10px -6px rgba(0, 0, 0, 0.4); backdrop-filter: blur(10px); color: #f9fafb; font-size: 12px; transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1); pointer-events: none; z-index: 100; }}'
        f'.hover-trigger:hover .hover-card {{ visibility: visible; opacity: 1; transform: translateX(-50%) translateY(0); }}'
        f'.hover-header {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; font-size: 13px; }}'
        f'.hover-title {{ font-weight: 700; color: #f9fafb; }}'
        f'.hover-role {{ color: #d1d5db; font-size: 11px; line-height: 1.4; margin-bottom: 8px; }}'
        f'.hover-meta {{ border-top: 1px solid #374151; padding-top: 6px; font-size: 10px; color: #9ca3af; display: flex; flex-direction: column; gap: 2px; }}'
        f'.hover-meta code {{ color: #34d399; background: rgba(52, 211, 153, 0.1); padding: 1px 4px; border-radius: 3px; }}'
        f'</style>'
        f'<div class="graph-wrapper">'
        f'<div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">'
        f'<span style="color: #f9fafb; font-weight: 700; font-size: 15px;">LangGraph Parallel Agent Execution</span>'
        f'<span style="color: #34d399; font-weight: 700; font-size: 14px;">{pct}%</span>'
        f'</div>'
        f'<div style="background-color: #1f2937; border-radius: 4px; height: 7px; width: 100%; margin-bottom: 14px; overflow: hidden;">'
        f'<div style="background-color: #10b981; height: 100%; width: {pct}%; transition: width 0.3s;"></div>'
        f'</div>'
        f'<div style="position: relative; width: {svg_width}px; height: {svg_height}px; margin: 0 auto;">'
        f'<svg width="{svg_width}" height="{svg_height}" style="display: block; position: absolute; left: 0; top: 0;">'
        f'{"".join(svg_elements)}'
        f'</svg>'
        f'{"".join(hover_card_elements)}'
        f'</div>'
        f'</div>'
    )
    return html



