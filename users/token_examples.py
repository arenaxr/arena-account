"""Example MQTT tokens for docs/mqtt-v1.md and docs/mqtt-v2.md.

The docs show the tokens this service issues under several conditions. They are generated from
the examples below, so they cannot drift from the code:

- `python3 manage.py token_examples` rewrites the docs;
- users/tests/test_token_examples.py fails when a doc differs from what the code issues now.

v2 tokens are requested the way clients request them, through `POST /user/v2/mqtt_auth` and the
device page, with the random session number fixed. The docs therefore follow changes to request
handling (user ids, token lifetimes) as well as to users/mqtt.py. `/user/mqtt_auth` refuses v1
requests (HTTP 426), so the v1 examples call generate_arena_token() directly, with ids built the
way the v1 API built them.

To add a token type, add a Section with its examples to V2_SECTIONS and a way to request it in
_request_v2(), then run the command.

This module needs a database: the command and the test both run it against a throwaway one.
"""

import datetime
import difflib
import os
import re
from dataclasses import dataclass
from pathlib import Path
from unittest import mock

import jwt
from django.conf import settings
from django.contrib.auth.models import AnonymousUser, User
from django.test import Client, override_settings

from .models import (
    SCENE_ANON_USERS_DEF,
    SCENE_PUBLIC_READ_DEF,
    SCENE_PUBLIC_WRITE_DEF,
    SCENE_USERS_DEF,
    SCENE_VIDEO_CONF_DEF,
    Namespace,
    Scene,
)
from .mqtt import generate_arena_token
from .tests.mqtt_keys import PRIVATE_KEY_PATH
from .versioning import API_V1, API_V2

DOCS_DIR = Path(settings.BASE_DIR) / "docs"
COMMAND = "python3 manage.py token_examples"

#: the random session number mqtt_auth adds to user ids, fixed so the docs do not change each run
SESSION_NUMBER = 123456789
ANONYMOUS = "anonymous-guest"

#: what the web client requests on a scene page
WEB_SCENE_PAGE = ("camid", "handleftid", "handrightid")


@dataclass(frozen=True)
class Example:
    title: str
    about: str
    user: str  # ANONYMOUS or a username from create_world()
    scene: str = None
    device: str = None
    client: str = "web"
    flags: tuple = ()


@dataclass(frozen=True)
class Section:
    title: str
    about: str
    examples: tuple


def create_world():
    """The users, scenes and grants every example runs against."""
    User.objects.create_user(username="alice", password="unused")
    bob = User.objects.create_user(username="bob", password="unused")
    User.objects.create_user(username="admin", password="unused", is_staff=True)

    Scene.objects.create(name="alice/private", public_read=False)
    Scene.objects.create(name="alice/no-guests", anonymous_users=False)
    Scene.objects.create(name="alice/whiteboard", public_write=True)
    Scene.objects.create(name="alice/no-avatars", users=False)
    Scene.objects.create(name="alice/no-video", video_conference=False)

    Scene.objects.create(name="alice/shared").editors.add(bob)
    Scene.objects.create(name="alice/showcase").viewers.add(bob)
    Namespace.objects.create(name="carol").editors.add(bob)
    Namespace.objects.create(name="dave").viewers.add(bob)


def _scene_tokens(versions):
    examples = [
        Example(
            "Anonymous visitor",
            "A visitor who is not logged in opens a scene on its page.",
            ANONYMOUS, scene="alice/lobby", flags=WEB_SCENE_PAGE,
        ),
        Example(
            "Logged-in visitor",
            "A logged-in user opens a scene they have no rights to. Their rights to other scenes"
            " are left out of a scene token.",
            "bob", scene="alice/lobby", flags=WEB_SCENE_PAGE,
        ),
        Example(
            "Scene owner",
            "The owner of the namespace opens one of its scenes.",
            "alice", scene="alice/lobby", flags=WEB_SCENE_PAGE,
        ),
        Example(
            "Scene editor",
            "A user who is an editor of someone else's scene opens it.",
            "bob", scene="alice/shared", flags=WEB_SCENE_PAGE,
        ),
        Example(
            "Scene viewer",
            "A user who is a viewer of someone else's scene opens it.",
            "bob", scene="alice/showcase", flags=WEB_SCENE_PAGE,
        ),
        Example(
            "Namespace editor",
            "A user who is an editor of someone else's namespace opens a scene in it.",
            "bob", scene="carol/studio", flags=WEB_SCENE_PAGE,
        ),
        Example(
            "Namespace viewer",
            "A user who is a viewer of someone else's namespace opens a scene in it.",
            "bob", scene="dave/gallery", flags=WEB_SCENE_PAGE,
        ),
        Example(
            "Staff in a scene",
            "A staff user opens someone else's scene.",
            "admin", scene="alice/lobby", flags=WEB_SCENE_PAGE,
        ),
        Example(
            "Python program",
            "The scene owner connects a Python program, which asks for no camera or hands.",
            "alice", scene="alice/lobby", client="py",
        ),
    ]
    if API_V2 in versions:
        examples += [
            Example(
                "Render-fusion host",
                "The scene owner connects a Unity client that asks for render-fusion host rights.",
                "alice", scene="alice/lobby", client="unity", flags=("camid", "renderfusionid"),
            ),
            Example(
                "Environment host",
                "The scene owner connects a Python program that asks for environment host rights.",
                "alice", scene="alice/lobby", client="py", flags=("environmentid",),
            ),
            Example(
                "Host request without write rights",
                "A logged-in user without write rights to the scene asks for both host rights.",
                "bob", scene="alice/lobby", client="unity",
                flags=("camid", "renderfusionid", "environmentid"),
            ),
        ]
    return Section(
        "Scene tokens",
        "Tokens for one scene: the 3D scene and build3d pages, Python programs and Unity clients.",
        tuple(examples),
    )


def _scene_settings():
    return Section(
        "Scene settings",
        "A visitor who is not logged in opens scenes whose owner changed the default settings.",
        (
            Example(
                "Public read off", "The scene is not readable by the public.",
                ANONYMOUS, scene="alice/private", flags=WEB_SCENE_PAGE,
            ),
            Example(
                "Anonymous users off", "The scene does not admit users who are not logged in.",
                ANONYMOUS, scene="alice/no-guests", flags=WEB_SCENE_PAGE,
            ),
            Example(
                "Public write on", "Anyone may change the scene's objects.",
                ANONYMOUS, scene="alice/whiteboard", flags=WEB_SCENE_PAGE,
            ),
            Example(
                "Users off", "The scene shows no user avatars, presence or chat.",
                ANONYMOUS, scene="alice/no-avatars", flags=WEB_SCENE_PAGE,
            ),
            Example(
                "Video conference off", "The scene has no video call.",
                ANONYMOUS, scene="alice/no-video", flags=WEB_SCENE_PAGE,
            ),
        ),
    )


def _general_tokens():
    return Section(
        "General tokens",
        "Tokens without a scene: the scenes, build, network and programs pages.",
        (
            Example(
                "Anonymous, no scene", "A visitor who is not logged in opens a general page.",
                ANONYMOUS,
            ),
            Example(
                "Logged in, no scene",
                "A logged-in user with rights to other scenes and namespaces opens a general page.",
                "bob",
            ),
            Example("Staff, no scene", "A staff user opens a general page.", "admin"),
        ),
    )


def _device_tokens():
    return Section(
        "Device tokens",
        "Tokens made with Generate Token on a device's page, for a device to use."
        " Device topics are the same in every API version.",
        (
            Example(
                "Device owner", "The owner of the namespace makes a token for one of its devices.",
                "bob", device="bob/sensor1",
            ),
            Example(
                "Staff device token", "A staff user makes a token for someone else's device.",
                "admin", device="bob/sensor1",
            ),
        ),
    )


V2_SECTIONS = (
    _scene_tokens((API_V2,)),
    _scene_settings(),
    _general_tokens(),
    _device_tokens(),
)

V1_SECTIONS = (
    _scene_tokens((API_V1,)),
    _scene_settings(),
    _general_tokens(),
)

DOCS = {
    API_V2: {
        "file": "mqtt-v2.md",
        "title": "Sample MQTT JWT Topic Permissions v2",
        "about": (
            "Tokens as `POST /user/v2/mqtt_auth` and the device page issue them today.",
        ),
        "sections": V2_SECTIONS,
    },
    API_V1: {
        "file": "mqtt-v1.md",
        "title": "Sample MQTT JWT Topic Permissions v1 (deprecated)",
        "about": (
            "`POST /user/mqtt_auth` no longer issues v1 tokens: it answers v1 requests with HTTP 426."
            " These examples call the v1 code that remains, with user ids built the way the v1 API"
            " built them, so they show what v1 tokens would contain today.",
        ),
        "sections": V1_SECTIONS,
    },
}


def render_docs():
    """Render every doc. Returns {path: text}. Needs a database; creates the example rows."""
    create_world()
    with override_settings(MQTT_TOKEN_PRIVKEY=PRIVATE_KEY_PATH), mock.patch(
        "users.api.secrets.randbits", return_value=SESSION_NUMBER
    ):
        return {DOCS_DIR / doc["file"]: _render_doc(version, doc) for version, doc in DOCS.items()}


def stale_docs(rendered):
    """{path: unified diff} for each doc on disk that differs from the rendered text."""
    stale = {}
    for path, text in rendered.items():
        current = path.read_text(encoding="utf-8") if path.exists() else ""
        if current != text:
            stale[path] = "".join(
                difflib.unified_diff(
                    current.splitlines(keepends=True),
                    text.splitlines(keepends=True),
                    fromfile=f"{path.name} (on disk)",
                    tofile=f"{path.name} (from the code)",
                )
            )
    return stale


# -- requesting tokens --


def _request_v2(example):
    """Request a v2 token the way its client does. Returns (token, seconds until it expires)."""
    client = Client()
    if example.user != ANONYMOUS:
        client.force_login(User.objects.get(username=example.user))
    issued = datetime.datetime.now(datetime.timezone.utc)
    if example.device:
        response = client.post(f"/user/v2/profile/devices/{example.device}", {"token": "1"})
        token = response.context["token"] if response.context else None
    else:
        response = client.post("/user/v2/mqtt_auth", _form(example))
        token = response.json().get("token") if response.status_code == 200 else None
    if not token:
        raise RuntimeError(f"{example.title}: no token (HTTP {response.status_code})")
    exp = jwt.decode(token, options={"verify_signature": False})["exp"]
    return token, exp - issued.timestamp()


def _form(example):
    form = {"username": example.user, "client": example.client}
    if example.scene:
        form["scene"] = example.scene
    for flag in example.flags:
        form[flag] = "true"
    return form


def _request_v1(example):
    """Mint a v1 token with ids built the way the v1 API built them. Returns (token, None)."""
    if example.user == ANONYMOUS:
        user = AnonymousUser()
    else:
        user = User.objects.get(username=example.user)
    userid = f"{SESSION_NUMBER:010d}_{example.user}"
    ids = {"userid": userid, "userclient": f"{userid}_{example.client}"}
    if "camid" in example.flags:
        ids["camid"] = f"camera_{userid}"
    if "handleftid" in example.flags:
        ids["handleftid"] = f"handLeft_{userid}"
    if "handrightid" in example.flags:
        ids["handrightid"] = f"handRight_{userid}"
    token = generate_arena_token(
        user=user, username=example.user, ns_scene=example.scene, ids=ids, version=API_V1
    )
    if not token:
        raise RuntimeError(f"{example.title}: no token")
    return token, None


# -- rendering --


def _render_doc(version, doc):
    lines = [
        f"<!-- Generated by `{COMMAND}` from users/token_examples.py. Do not edit by hand. -->",
        "",
        f"# {doc['title']}",
        "",
        *doc["about"],
        "",
        "Every example uses the same users:",
        "",
        *[f"- {_describe_user(user.username)}" for user in User.objects.order_by("username")],
        f"- {_describe_user(ANONYMOUS)}",
        "",
        "Scenes use the default settings unless the example says otherwise."
        f" User ids end in a random session number, shown here as `{SESSION_NUMBER:010d}`.",
        "",
        "## Contents",
        "",
    ]
    titles = set()
    for section in doc["sections"]:
        lines.append(f"- [{section.title}](#{_anchor(section.title)})")
        for example in section.examples:
            assert example.title not in titles, f"duplicate example title: {example.title}"
            titles.add(example.title)
            lines.append(f"  - [{example.title}](#{_anchor(example.title)})")
    for section in doc["sections"]:
        lines += ["", f"## {section.title}", "", section.about]
        for example in section.examples:
            lines += ["", *_render_example(version, example)]
    return "\n".join(lines) + "\n"


def _render_example(version, example):
    if version == API_V2:
        token, lifetime = _request_v2(example)
    else:
        token, lifetime = _request_v1(example)
    claims = jwt.decode(token, options={"verify_signature": False})
    header = jwt.get_unverified_header(token)

    lines = [f"### {example.title}", "", example.about, ""]
    lines.append(f"- Request: {_describe_request(version, example)}")
    lines.append(f"- User: {_describe_user(example.user)}")
    if example.scene:
        lines.append(f"- Scene settings: {_describe_scene(example.scene)}")
    token_line = f"`sub` is `{claims['sub']}`"
    if lifetime is not None:
        token_line += f", expires {_describe_duration(lifetime)} after it is issued"
    lines.append(f"- Token: {token_line}")
    if "room" in claims:
        kid = header.get("kid")
        kid = "the server's `HOSTNAME`" if kid == os.getenv("HOSTNAME") else f"`{kid}`"
        lines.append(
            f"- Video call: `aud` is `{claims['aud']}`, `iss` is `{claims['iss']}`,"
            f" `room` is `{claims['room']}`; header `kid` is {kid}"
        )
    else:
        lines.append("- Video call: none")
    lines += ["", "MQTT Publish topics:", ""]
    lines += _topic_list(claims.get("publ"))
    lines += ["", "MQTT Subscribe topics:", ""]
    lines += _topic_list(claims.get("subs"))
    return lines


def _describe_request(version, example):
    if example.device:
        return f"Generate Token on the device page, `POST /user/v2/profile/devices/{example.device}`"
    params = [f"`{key}={value}`" for key, value in _form(example).items() if key != "username"]
    if version == API_V2:
        return "`POST /user/v2/mqtt_auth` with " + ", ".join(params)
    return "v1 parameters " + ", ".join(params)


def _describe_user(username):
    if username == ANONYMOUS:
        return f"`{ANONYMOUS}`, not logged in"
    user = User.objects.get(username=username)
    rights = ["staff"] if user.is_staff else []
    rights.append(f"owns `{username}`")
    for kind, objects in (
        ("editor of the scene", Scene.objects.filter(editors=user)),
        ("viewer of the scene", Scene.objects.filter(viewers=user)),
        ("editor of the namespace", Namespace.objects.filter(editors=user)),
        ("viewer of the namespace", Namespace.objects.filter(viewers=user)),
    ):
        rights += [f"{kind} `{obj.name}`" for obj in objects.order_by("name")]
    return f"`{username}`, logged in: " + ", ".join(rights)


def _describe_scene(name):
    scene = Scene.objects.filter(name=name).first()
    if not scene:
        return "defaults"
    changes = []
    for field, default, label in (
        ("public_read", SCENE_PUBLIC_READ_DEF, "public read"),
        ("public_write", SCENE_PUBLIC_WRITE_DEF, "public write"),
        ("anonymous_users", SCENE_ANON_USERS_DEF, "anonymous users"),
        ("users", SCENE_USERS_DEF, "users"),
        ("video_conference", SCENE_VIDEO_CONF_DEF, "video conference"),
    ):
        value = getattr(scene, field)
        if value != default:
            changes.append(f"{label} {'on' if value else 'off'}")
    return ", ".join(changes) or "defaults"


def _describe_duration(seconds):
    minutes = round(seconds / 60)
    for unit, size in (("day", 24 * 60), ("hour", 60), ("minute", 1)):
        if minutes >= size and minutes % size == 0:
            count = minutes // size
            return f"{count} {unit}{'s' if count != 1 else ''}"
    return f"{minutes} minutes"


def _topic_list(topics):
    if not topics:
        return ["- none"]
    return [f"- `{topic}`" for topic in topics]


def _anchor(title):
    """The anchor GitHub gives a heading."""
    return re.sub(r"[^a-z0-9 _-]", "", title.lower()).replace(" ", "-")
