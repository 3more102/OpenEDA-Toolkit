"""Example OpenEDA plugin: enforce a maximum number of failed built-in stages."""

def audit_qor(ctx, cfg):
    failed = [name for name, stage in ctx.report.get("stages", {}).items() if not stage.get("success", True)]
    limit = int(cfg.get("max_failed_stages", 0))
    out = ctx.artifacts_dir / "qor_audit.txt"
    out.write_text("\n".join(failed) + ("\n" if failed else "PASS\n"), encoding="utf-8")
    return {
        "success": len(failed) <= limit,
        "failed_stage_count": len(failed),
        "failed_stages": failed,
        "limit": limit,
        "artifact": str(out),
    }

OPENEDA_PLUGIN = {
    "name": "qor_audit",
    "version": "1.0.0",
    "api_version": "1",
    "description": "Example project-specific QoR gate",
    "stages": {"audit": audit_qor},
}
