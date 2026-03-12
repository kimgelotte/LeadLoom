from .base import Job, BaseSpider
from .indeed import IndeedSpider, IndeedPlaywrightSpider
from .jobbsafari import JobbsafariSpider
from .linkedin import LinkedInSpider
from .platsbanken import PlatsbankenSpider

__all__ = [
    "Job",
    "BaseSpider",
    "IndeedSpider",
    "IndeedPlaywrightSpider",
    "JobbsafariSpider",
    "LinkedInSpider",
    "PlatsbankenSpider",
]
