"""Safe automatic scripture projection controller."""

def apply_automatic_projection(result):
    """Update Preview from a clear candidate and optionally project it.

    Automatic Projection OFF:
        A clear candidate may update Preview, but never the audience.

    Automatic Projection ON:
        Only a clear, available candidate with actual verses is projected.
    """
    from app_preferences import get_settings
    import presentation_state

    settings = get_settings()
    enabled = settings["automatic_projection"]

    candidate = result.get("primary_candidate")

    if not candidate:
        return {
            "success": True,
            "status": (
                "ambiguous"
                if result.get("ambiguous")
                else "no_candidate"
            ),
            "automatic_projection_enabled": enabled,
            "preview_updated": False,
            "audience_updated": False,
        }

    if (
        not candidate.get("passage_available")
        or not candidate.get("passage")
        or candidate.get("passage_translation")
            != result.get("selected_translation")
    ):
        return {
            "success": True,
            "status": "unavailable",
            "automatic_projection_enabled": enabled,
            "preview_updated": False,
            "audience_updated": False,
        }

    translation = result["selected_translation"]
    presentation_state.set_preview(
        candidate["passage"],
        translation,
    )

    if not enabled:
        return {
            "success": True,
            "status": "preview_only",
            "automatic_projection_enabled": False,
            "preview_updated": True,
            "audience_updated": False,
        }

    presentation_state.display_preview()

    return {
        "success": True,
        "status": "projected",
        "automatic_projection_enabled": True,
        "preview_updated": True,
        "audience_updated": True,
    }
