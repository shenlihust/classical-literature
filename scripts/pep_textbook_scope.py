"""Scope of textbook labels for the four audited lower-term volumes."""

import re

LOWER_VOLUMES = {"pep-primary-4b-2019", "pep-primary-5b-2019", "pep-primary-6b-2019", "pep-junior-9b-2018"}
VOLUMES = LOWER_VOLUMES | {"pep-junior-8b-2024"}


def is_standalone(volume_id: str, work_id: str, section: str, page: str) -> bool:
    if volume_id not in VOLUMES:
        raise ValueError(f"未审核的教材册次：{volume_id}")
    # These records were created as snippets from other texts or collections.
    if work_id.startswith("pep-excerpt:"):
        return False
    if volume_id == "pep-junior-8b-2024":
        return "思考探究" not in section and "积累拓展" not in section
    if volume_id == "pep-junior-9b-2018":
        return bool(re.fullmatch(r"课外古诗词诵读（[一二]）|第[三六]单元·第\d+课(?:·(?:词四首|诗词曲五首))?", section))
    if section.endswith("·日积月累"):
        # These pages are collections of attributed sayings, not independent works.
        return (volume_id, page) not in {
            ("pep-primary-4b-2019", "120"),
            ("pep-primary-5b-2019", "118"),
            ("pep-primary-6b-2019", "40"),
            ("pep-primary-6b-2019", "78"),
            ("pep-primary-6b-2019", "96"),
        }
    if volume_id == "pep-primary-6b-2019" and re.fullmatch(r"古诗词诵读·第\d+首", section):
        return True
    return bool(re.fullmatch(r"第[一二三四五六七八]单元·第\d+课(?:·(?:古诗(?:词)?三首|文言文二则))?", section))
