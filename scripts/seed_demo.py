"""Create both demo projects and run their analyses end to end (used by `make demo`)."""

from __future__ import annotations

import asyncio

from app.db import AnalysisRun, Project, SessionLocal, init_db
from app.services import projects as svc
from app.services import runs


async def main() -> None:
    init_db()
    with SessionLocal() as db:
        existing = {p.scenario for p in db.query(Project).all() if p.scenario}
    for scenario in ("payments", "crm"):
        if scenario in existing:
            print(f"{scenario}: demo project already exists, skipping")
            continue
        project = svc.create_demo_project(scenario)
        run, _ = await runs.start_run(project.id)
        await runs.wait_for(run.id)
        with SessionLocal() as db:
            r = db.get(AnalysisRun, run.id)
            cov = (r.assessment_json or {}).get("coverage") or {}
            print(f"{scenario}: run {r.id} {r.status}; coverage {cov.get('score')}; project {project.id}")


if __name__ == "__main__":
    asyncio.run(main())
