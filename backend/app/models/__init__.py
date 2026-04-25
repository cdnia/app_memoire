"""
Re-exports des modèles SQLAlchemy.

Permet l'import groupé `from app.models import Student, Subject, Grade`
depuis les autres modules de l'application (store, alembic env, tests).

Ces imports déclenchent aussi le chargement effectif des classes par
SQLAlchemy : l'attribut Base.metadata.tables n'est rempli qu'après
l'import du module qui définit la classe. C'est essentiel pour Alembic
(sous-étape 3e) qui auto-découvre les tables via Base.metadata.
"""
from app.models.grade import Grade
from app.models.student import Student
from app.models.subject import Subject

__all__ = ["Grade", "Student", "Subject"]