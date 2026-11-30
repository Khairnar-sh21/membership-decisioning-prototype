"""Membership decisioning API.

Run locally:   uvicorn api.main:app --reload
Interactive docs at http://127.0.0.1:8000/docs
"""
from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from engine import CONTRACT_VERSION, MemberNotFound, decide, get_repository

repo = get_repository()

app = FastAPI(
    title="Membership Decisioning API (concept prototype)",
    version=CONTRACT_VERSION,
    description=(
        "Returns what a member is eligible for and should see in a MyBSWHealth-style app. "
        "Concept prototype with fictional data; not affiliated with Baylor Scott & White Health."
    ),
)


class Viewer(BaseModel):
    viewerId: str
    relationship: Literal["SELF", "PROXY"]


class Program(BaseModel):
    programId: str
    displayName: str
    sponsorClientId: str = Field(description="Client the program is attributed to, chosen by precedence")
    availableUntil: Optional[date] = Field(None, description="Last day the program is available; null if open-ended")
    basis: Literal["ENTITLED", "CONTINUITY_OF_CARE"]


class NavChild(BaseModel):
    id: str
    label: str
    route: str


class NavItem(BaseModel):
    id: str
    label: str
    route: str
    order: int
    children: Optional[list[NavChild]] = None


class HomeBanner(BaseModel):
    key: str = Field(description="Content key the app resolves to copy and imagery")
    sponsorDisplayName: Optional[str] = None


class Content(BaseModel):
    homeBanner: HomeBanner


class Restriction(BaseModel):
    code: Literal["ADOLESCENT_PROXY", "PROXY_NOT_AUTHORIZED"]
    affects: Optional[list[str]] = None
    detail: str


class Profile(BaseModel):
    memberId: str
    firstName: str
    relationship: Literal["SELF", "PARENT_OF_MINOR", "AUTHORIZED_ADULT"]
    access: Literal["FULL", "LIMITED"] = Field(description="LIMITED when the person is 13-17 (adolescent confidentiality)")
    validUntil: Optional[date] = None


class TraceLine(BaseModel):
    rule: str
    outcome: Literal["pass", "fail", "info"]
    detail: str


class Experience(BaseModel):
    contractVersion: str
    rulesetVersion: str
    memberId: str
    viewer: Viewer
    asOf: date
    access: Literal["GRANTED", "DENIED"]
    populations: list[Literal["PATIENT", "BSWH_EMPLOYEE", "QUALITY_ALLIANCE", "EMPLOYER_CLIENT"]]
    features: list[str]
    programs: list[Program]
    navigation: list[NavItem]
    content: Content
    restrictions: list[Restriction]
    profiles: list[Profile] = Field(default_factory=list,
                                    description="Profiles the signed-in member can switch to (self first). Empty for proxy views. Added in 1.1")
    trace: Optional[list[TraceLine]] = Field(None, description="Internal callers only")


class Problem(BaseModel):
    detail: str


@app.get("/health", tags=["operations"])
def health() -> dict:
    return {"status": "ok", "dataSource": repo.name, "contractVersion": CONTRACT_VERSION}


@app.get(
    "/v1/members/{memberId}/experience",
    response_model=Experience,
    responses={403: {"model": Experience, "description": "Viewer is not authorized, or trace requested by a non-internal caller"},
               404: {"model": Problem, "description": "Member not found"}},
    tags=["decisioning"],
    summary="Decide what a member is eligible for and should see",
)
def get_experience(
    memberId: str,
    asOf: Optional[date] = Query(None, description="Decision date; defaults to today. Use future dates to preview contract changes."),
    viewerId: Optional[str] = Query(None, description="Signed-in user; defaults to the member. A different ID is treated as a proxy."),
    includeTrace: bool = Query(False, description="Return the rule-by-rule trace. Internal callers only."),
    x_caller_scope: Optional[str] = Header(None, alias="X-Caller-Scope", description="'internal' for support and debugging tools"),
):
    if includeTrace and x_caller_scope != "internal":
        raise HTTPException(403, "The decision trace is available to internal callers only")
    try:
        out = decide(repo, memberId, asOf, viewerId, includeTrace)
    except MemberNotFound:
        raise HTTPException(404, f"Member {memberId} not found")
    if out["access"] == "DENIED":
        return JSONResponse(status_code=403, content=out)
    return out


@app.get("/v1/clients/{clientId}/configuration", tags=["configuration"],
         summary="Read a client's membership configuration (internal)",
         responses={404: {"model": Problem}})
def get_client_configuration(clientId: str, x_caller_scope: Optional[str] = Header(None, alias="X-Caller-Scope")):
    if x_caller_scope != "internal":
        raise HTTPException(403, "Client configuration is available to internal callers only")
    client = repo.get_client(clientId)
    if client is None:
        raise HTTPException(404, f"Client {clientId} not found")
    return client
