"""Files that let a phone open this site's links inside the store app (Universal Links and App Links).

Both answer "not found" until the center sets the app's identifiers in the environment, so a site
without a store app advertises nothing."""

from fastapi import APIRouter, HTTPException

from ..config import get_config

router = APIRouter(include_in_schema=False)


@router.get("/.well-known/apple-app-site-association")
def apple() -> dict:
    app_id = get_config().ios_app_id.strip()
    if not app_id:
        raise HTTPException(404, "not found")
    return {
        "applinks": {
            "details": [
                {
                    "appIDs": [app_id],
                    "components": [
                        {"/": "/", "?": {"invite": "?*"}, "comment": "family invitation"},
                        {"/": "/", "?": {"pay": "?*"}, "comment": "back from the payment page"},
                        {
                            "/": "/",
                            "?": {"tab": "?*"},
                            "comment": "open a notification on the right tab",
                        },
                    ],
                }
            ]
        }
    }


@router.get("/.well-known/assetlinks.json")
def android() -> list:
    cfg = get_config()
    prints = [f.strip().upper() for f in cfg.android_cert_sha256.split(",") if f.strip()]
    if not cfg.android_package.strip() or not prints:
        raise HTTPException(404, "not found")
    return [
        {
            "relation": ["delegate_permission/common/handle_all_urls"],
            "target": {
                "namespace": "android_app",
                "package_name": cfg.android_package.strip(),
                "sha256_cert_fingerprints": prints,
            },
        }
    ]
