from requests import RequestException

from jubi.api.core.models.resume_analysis import ResumeModelResponse
from jubi.exceptions.exceptions import NotificationError
from jubi.integrations.notifications import Notifications


class NotificationService:
    def __init__(self, notification: Notifications):
        self.notification_handler = notification

    def send_add_notification(self, position_name: str, company_name: str):
        try:
            self.notification_handler.add_notif(position_name, company_name)

        except RequestException as r:
            raise NotificationError(f"Notification Failed {r}")

    def send_analysis_notification(self, response: ResumeModelResponse):
        try:
            self.notification_handler.analysis_notif(response)
        except RequestException as r:
            raise NotificationError(f"Notification Failed {r}")
