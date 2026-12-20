"""All /admin/... routes. `require_admin` on the parent router means every one of them
returns 403 for teachers and students - no route can forget the check."""
from fastapi import APIRouter, Depends

from app.core.deps import require_admin
from app.routers.admin import academics, grades, offerings, people, settings

router = APIRouter(prefix="/admin", dependencies=[Depends(require_admin)])
router.include_router(academics.router)
router.include_router(offerings.router)
router.include_router(people.router)
router.include_router(settings.router)
router.include_router(grades.router)
