from fastapi import APIRouter

from app.api.dependencies import CurrentUser, DbSession
from app.api.schemas import (
    EvalTokenRequest,
    LoginRequest,
    TokenResponse,
    UserProfileResponse,
    UserRegistrationRequest,
    UserProfileUpdateRequest,
)
from app.services import auth
from app.services.cities import canonical_city, list_cities
from app.services.preferences import normalize_allergens

router = APIRouter(prefix="/api")


@router.get("/cities", response_model=list[str])
def city_list_endpoint(session: DbSession) -> list[str]:
    return list_cities(session)


@router.post("/eval/token", response_model=TokenResponse)
def create_eval_token_endpoint(
    profile: EvalTokenRequest, session: DbSession
) -> TokenResponse:
    return TokenResponse(
        token=auth.create_eval_token(
            session,
            diet=profile.diet,
            allergens=profile.allergens,
            city=profile.city,
            budget=profile.budget,
        )
    )


@router.post("/auth/signup", response_model=TokenResponse)
def register_endpoint(
    payload: UserRegistrationRequest, session: DbSession
) -> TokenResponse:
    return TokenResponse(
        token=auth.register_user(
            session,
            email=payload.email,
            password=payload.password,
            address=payload.address,
            city=payload.city,
            diet=payload.diet,
            allergens=payload.allergens,
            default_budget=payload.default_budget,
        )
    )


@router.post("/auth/login", response_model=TokenResponse)
def login_endpoint(payload: LoginRequest, session: DbSession) -> TokenResponse:
    return TokenResponse(
        token=auth.login_user(
            session,
            email=payload.email,
            password=payload.password,
        )
    )


@router.get("/profile", response_model=UserProfileResponse)
def get_profile_endpoint(
    user: CurrentUser, session: DbSession
) -> UserProfileResponse:
    return UserProfileResponse(
        id=user.id,
        email=user.email,
        address=user.address,
        city=canonical_city(session, user.city),
        diet=user.diet,
        allergens=normalize_allergens(user.allergens),
        default_budget=user.default_budget,
    )


@router.patch("/profile", response_model=UserProfileResponse)
def update_profile_endpoint(
    payload: UserProfileUpdateRequest,
    user: CurrentUser,
    session: DbSession,
) -> UserProfileResponse:
    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "city":
            value = canonical_city(session, value)
        elif field == "allergens":
            value = normalize_allergens(value)
        setattr(user, field, value)
    session.flush()
    return UserProfileResponse(
        id=user.id,
        email=user.email,
        address=user.address,
        city=user.city,
        diet=user.diet,
        allergens=normalize_allergens(user.allergens),
        default_budget=user.default_budget,
    )
