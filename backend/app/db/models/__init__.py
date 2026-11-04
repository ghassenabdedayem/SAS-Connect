"""Modèles SQLAlchemy — un module par agrégat. Importer ce paquet enregistre toutes les tables."""

from app.db.models.app_setting import PAYMENT_MODULE_KEY, AppSetting
from app.db.models.app_user import AppUser
from app.db.models.auth import (
    CustomerLoginAttempt,
    OtpAttempt,
    OtpChallenge,
    RefreshToken,
    StaffLoginAttempt,
)
from app.db.models.customer import Customer, CustomerDevice
from app.db.models.history import (
    PaymentStatusHistory,
    ReleaseWindowHistory,
    StatusHistory,
    StepApplicabilityHistory,
)
from app.db.models.notification import NotificationLog
from app.db.models.repair_order import ReferenceSequence, RepairOrder, RepairOrderStep
from app.db.models.vehicle import Vehicle

__all__ = [
    "PAYMENT_MODULE_KEY",
    "AppSetting",
    "AppUser",
    "Customer",
    "CustomerDevice",
    "CustomerLoginAttempt",
    "NotificationLog",
    "OtpAttempt",
    "OtpChallenge",
    "PaymentStatusHistory",
    "ReferenceSequence",
    "RefreshToken",
    "ReleaseWindowHistory",
    "RepairOrder",
    "RepairOrderStep",
    "StaffLoginAttempt",
    "StatusHistory",
    "StepApplicabilityHistory",
    "Vehicle",
]
