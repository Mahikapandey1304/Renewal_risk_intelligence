#!/usr/bin/env python3
"""
CLI entry point for the Renewal Risk Intelligence Engine.

Usage:
    python main.py                  # show all accounts renewing in 90 days
    python main.py --account 1007   # drill into a specific account
    python main.py --tier High      # filter by risk tier
    python main.py --refresh        # force re-run LLM pipeline (clears cache)
"""

import argparse
import sys

from rich.console import Console
from rich.table import Table
from rich import box
from rich.panel import Panel
from rich.text import Text

from pipeline import run_pipeline, clear_cache

console = Console()

TIER_COLORS = {
    "High":   "bold red",
    "Medium": "bold yellow",
    "Low":    "bold green",
}

URGENCY_COLORS = {
    "immediate":    "bold red",
    "this_week":    "bold yellow",
    "this_quarter": "cyan",
}


def print_summary_table(df, tier_filter=None):
    if tier_filter:
        df = df[df["risk_tier"] == tier_filter]

    table = Table(
        title=f"Renewal Risk — Next 90 Days ({len(df)} accounts)",
        box=box.ROUNDED,
        show_lines=True,
    )
    table.add_column("Account", style="bold white", no_wrap=True)
    table.add_column("ARR", justify="right")
    table.add_column("Renewal", justify="center")
    table.add_column("Days", justify="center")
    table.add_column("Tier", justify="center")
    table.add_column("Score", justify="center")
    table.add_column("SDK", justify="center")
    table.add_column("NPS", justify="center")
    table.add_column("P1s", justify="center")

    for _, row in df.iterrows():
        tier = row["risk_tier"]
        color = TIER_COLORS.get(tier, "white")
        sdk_flag = "⚠️ DEPRECATED" if row.get("sdk_deprecated") else row.get("sdk_version", "")
        days = row.get("days_to_renewal", "?")
        days_str = f"{days}d" if isinstance(days, (int, float)) else str(days)
        if isinstance(days, (int, float)) and days < 0:
            days_str = f"[red]{days}d OVERDUE[/red]"

        table.add_row(
            f"{row['account_name']} ({row['account_id']})",
            f"${row['arr']:,}",
            str(row["contract_end_date"])[:10],
            days_str,
            f"[{color}]{tier}[/{color}]",
            f"{row['risk_score']:.0f}",
            sdk_flag,
            f"{row.get('nps_score', '?')}/10",
            str(int(row.get("p1_ticket_count", 0))),
        )

    console.print(table)


def print_account_detail(row):
    tier = row["risk_tier"]
    color = TIER_COLORS.get(tier, "white")

    header = Text(
        f"{row['account_name']} (ID: {row['account_id']})  •  "
        f"ARR: ${row['arr']:,}  •  Tier: {tier}  •  Score: {row['risk_score']:.0f}/100",
        style=f"{color}",
    )
    console.print(Panel(header, title="Account Detail", border_style=color.replace("bold ", "")))

    # Signals summary
    console.print("\n[bold]Risk Signals:[/bold]")
    console.print(f"  Usage trend:     {row.get('usage_trend_ratio', 1.0):.2f}x  "
                  f"(score component: {row.get('score_usage', 0):.0f}/100)")
    console.print(f"  Support health:  P1s={int(row.get('p1_ticket_count', 0))}, "
                  f"Open/Esc={int(row.get('open_escalated_count', 0))}  "
                  f"(score component: {row.get('score_support', 0):.0f}/100)")
    console.print(f"  NPS:             {row.get('nps_score', '?')}/10 ({row.get('nps_tier', '?')})  "
                  f"(score component: {row.get('score_nps', 0):.0f}/100)")
    console.print(f"  CSM qualitative: (score component: {row.get('score_csm', 0):.0f}/100)")
    console.print(f"  SDK risk:        {row.get('sdk_version', '?')} "
                  f"deprecated={row.get('sdk_deprecated', False)}  "
                  f"(score component: {row.get('score_sdk', 0):.0f}/100)")

    signals = row.get("csm_signals", {})
    if signals:
        console.print("\n[bold]CSM Signals:[/bold]")
        for k, v in signals.items():
            if k in ("raw_note", "competitor_names"):
                continue
            if v:
                console.print(f"  {k}: [yellow]{v}[/yellow]")

    # LLM explanation
    exp = row.get("explanation", {})
    if exp and exp.get("risk_summary"):
        urgency = exp.get("urgency", "this_quarter")
        uc = URGENCY_COLORS.get(urgency, "cyan")
        console.print(
            Panel(
                f"[bold]Summary:[/bold] {exp['risk_summary']}\n\n"
                f"[bold]Top Signals:[/bold]\n" +
                "\n".join(f"  • {s}" for s in exp.get("top_signals", [])) +
                f"\n\n[bold]Recommended Action:[/bold] {exp.get('recommended_action', '')}\n"
                f"\n[bold]Urgency:[/bold] [{uc}]{urgency.upper()}[/{uc}]",
                title="LLM Assessment",
                border_style="cyan",
            )
        )

    nps_comment = row.get("verbatim_comment_translated") or row.get("verbatim_comment", "")
    if nps_comment:
        console.print(f'\n[bold]NPS Verbatim:[/bold] "{nps_comment}"')

    raw = (signals or {}).get("raw_note", "")
    if raw:
        console.print(f"\n[bold]CSM Notes:[/bold]")
        console.print(Panel(raw[:800] + ("..." if len(raw) > 800 else ""), border_style="dim"))


def print_insights(insights):
    if not insights:
        console.print("[dim]No cross-account insights generated.[/dim]")
        return

    console.print("\n[bold cyan]Non-Obvious Portfolio Insights[/bold cyan]\n")
    sev_colors = {"critical": "bold red", "high": "bold yellow", "medium": "cyan"}

    for i, ins in enumerate(insights, 1):
        sev = ins.get("severity", "medium")
        color = sev_colors.get(sev, "cyan")
        accounts_str = ", ".join(ins.get("affected_accounts", []))
        console.print(
            Panel(
                f"[bold]{ins.get('title', '')}[/bold]\n\n"
                f"{ins.get('description', '')}\n\n"
                f"[bold]Affected:[/bold] {accounts_str}\n"
                f"[bold]Severity:[/bold] [{color}]{sev.upper()}[/{color}]",
                title=f"Insight #{i}",
                border_style=color.replace("bold ", ""),
            )
        )


def main():
    parser = argparse.ArgumentParser(description="Renewal Risk Intelligence CLI")
    parser.add_argument("--account", type=int, help="Drill into a specific account ID")
    parser.add_argument("--tier", choices=["High", "Medium", "Low"], help="Filter by risk tier")
    parser.add_argument("--refresh", action="store_true", help="Force re-run LLM pipeline")
    parser.add_argument("--insights", action="store_true", help="Show only portfolio insights")
    args = parser.parse_args()

    if args.refresh:
        clear_cache()

    console.print("[bold cyan]Renewal Risk Intelligence Engine[/bold cyan]")
    console.print("Running pipeline... (first run calls GPT-4o, subsequent runs use cache)\n")

    try:
        df, insights = run_pipeline(force_rerun=args.refresh)
    except EnvironmentError as e:
        console.print(f"[bold red]Error:[/bold red] {e}")
        sys.exit(1)

    if args.insights:
        print_insights(insights)
        return

    if args.account:
        matches = df[df["account_id"] == args.account]
        if matches.empty:
            console.print(f"[red]Account {args.account} not found in renewal window.[/red]")
            sys.exit(1)
        print_account_detail(matches.iloc[0])
        return

    print_summary_table(df, tier_filter=args.tier)

    # Print insights at the bottom
    print_insights(insights)

    console.print(
        f"\n[dim]Run [bold]python main.py --account <id>[/bold] for account detail. "
        f"Run [bold]streamlit run app.py[/bold] for interactive dashboard.[/dim]"
    )


if __name__ == "__main__":
    main()
