"""Importing this package registers every table class with SQLAlchemy."""
from app.models.academics import (
    AcademicSession,
    SessionHoliday,
    ClassOffering,
    CollegeInfo,
    Enrollment,
    Program,
    Section,
    Setting,
    Subject,
    TeacherAssignment,
)
from app.models.announcements import ChatRead, Message, MessageHide, Poll, PollOption, PollVote
from app.models.assignments import (
    Assignment,
    AssignmentQuestion,
    DiscussionReply,
    ReminderSent,
    StoredFile,
    Submission,
    SubmissionVersion,
    submission_files,
    version_files,
)
from app.models.grades import ComponentMark, GradeComponent, GradeScale
from app.models.applicants import Applicant, ApplicantDocument, ApplicantNote, DocumentKind
from app.models.attendance import AttendanceAudit, AttendanceRecord, AttendanceSheet
from app.models.base import Base
from app.models.calls import AbsenceCall
from app.models.changes import ChangeLog, ChangeRow
from app.models.employees import Department, Employee, EmployeeLeave, EmployeeLeaveDay
from app.models.levels import ManagementRight, ProgramHead, UserLevel
from app.models.notices import Notice, NoticePerson
from app.models.notifications import Notification, NotificationSettings
from app.models.requests import StudentRequest, request_classes
from app.models.resources import Resource, ResourceQuestion, ResourceReaction, ResourceView
from app.models.salary import SalaryAccount, SalaryLine, SalaryQuestion, SalaryRate, SalarySlip, SalaryTerm
from app.models.staff_times import ClassTaught, QrScreen, StaffDay, StaffPhone, StaffScan, TimeRequest
from app.models.timetable import ClassAction, ClassChange, ClassHour, ClassTime
from app.models.users import BackupCode, DeviceToken, LoginCode, LoginDevice, RefreshToken, StudentLogin, StudentProfile, StudentStatus, TeacherProfile, User

__all__ = [
    "Notice",
    "NoticePerson",
    "ResourceQuestion",
    "ResourceReaction",
    "ResourceView",
    "SalaryAccount",
    "SalaryLine",
    "SalaryQuestion",
    "SalaryRate",
    "SalarySlip",
    "SalaryTerm",
    "ClassTaught",
    "QrScreen",
    "StaffDay",
    "StaffPhone",
    "StaffScan",
    "TimeRequest",
    "Department",
    "Employee",
    "EmployeeLeave",
    "EmployeeLeaveDay",
    "ClassAction",
    "ClassChange",
    "ClassHour",
    "ClassTime",
    "StudentLogin",
    "Applicant",
    "ApplicantDocument",
    "ApplicantNote",
    "DocumentKind",
    "AbsenceCall",
    "Notification",
    "NotificationSettings",
    "ChatRead",
    "Message",
    "MessageHide",
    "Poll",
    "PollOption",
    "PollVote",
    "AcademicSession",
    "SessionHoliday",
    "Assignment",
    "AssignmentQuestion",
    "AttendanceAudit",
    "AttendanceRecord",
    "AttendanceSheet",
    "Base",
    "ChangeLog",
    "ChangeRow",
    "ComponentMark",
    "DeviceToken",
    "DiscussionReply",
    "GradeComponent",
    "ManagementRight",
    "ProgramHead",
    "UserLevel",
    "GradeScale",
    "ClassOffering",
    "CollegeInfo",
    "Enrollment",
    "Program",
    "BackupCode",
    "LoginCode",
    "LoginDevice",
    "RefreshToken",
    "ReminderSent",
    "Resource",
    "Section",
    "Setting",
    "StoredFile",
    "StudentProfile",
    "StudentRequest",
    "StudentStatus",
    "Submission",
    "SubmissionVersion",
    "Subject",
    "TeacherAssignment",
    "TeacherProfile",
    "User",
    "request_classes",
    "submission_files",
    "version_files",
]
