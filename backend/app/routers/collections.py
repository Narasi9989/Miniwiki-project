"""Collections controller: CRUD and article membership."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, status
from sqlalchemy.orm import Session

from app.auth.dependencies import ContributorUser, CurrentUser
from app.database.session import get_db
from app.schemas.collection import CollectionCreate, CollectionDetailOut, CollectionOut, CollectionUpdate
from app.services.collection_service import CollectionService

router = APIRouter(prefix="/collections", tags=["Collections"])


def get_collection_service(db: Annotated[Session, Depends(get_db)]) -> CollectionService:
    return CollectionService(db)


CollectionServiceDep = Annotated[CollectionService, Depends(get_collection_service)]


@router.get("", response_model=list[CollectionOut], summary="List all collections")
def list_collections(user: CurrentUser, service: CollectionServiceDep) -> list[CollectionOut]:
    return service.list_collections(user)


@router.post(
    "", response_model=CollectionOut, status_code=status.HTTP_201_CREATED, summary="Create a collection (Admin/Editor)"
)
def create_collection(
    payload: CollectionCreate, user: ContributorUser, service: CollectionServiceDep
) -> CollectionOut:
    return service.create_collection(payload, user)


@router.get("/{collection_id}", response_model=CollectionDetailOut, summary="Get a collection and its articles")
def get_collection(
    collection_id: Annotated[int, Path(ge=1)], user: CurrentUser, service: CollectionServiceDep
) -> CollectionDetailOut:
    return service.get_collection(collection_id, user)


@router.patch(
    "/{collection_id}", response_model=CollectionOut, summary="Rename/describe a collection (owner or Admin)"
)
def update_collection(
    collection_id: Annotated[int, Path(ge=1)],
    payload: CollectionUpdate,
    user: ContributorUser,
    service: CollectionServiceDep,
) -> CollectionOut:
    return service.update_collection(collection_id, payload, user)


@router.delete(
    "/{collection_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a collection (owner or Admin)"
)
def delete_collection(
    collection_id: Annotated[int, Path(ge=1)], user: ContributorUser, service: CollectionServiceDep
) -> None:
    service.delete_collection(collection_id, user)


@router.post(
    "/{collection_id}/articles/{article_id}",
    response_model=CollectionDetailOut,
    summary="Add an article to a collection (owner or Admin)",
)
def add_article(
    collection_id: Annotated[int, Path(ge=1)],
    article_id: Annotated[int, Path(ge=1)],
    user: ContributorUser,
    service: CollectionServiceDep,
) -> CollectionDetailOut:
    return service.add_article(collection_id, article_id, user)


@router.delete(
    "/{collection_id}/articles/{article_id}",
    response_model=CollectionDetailOut,
    summary="Remove an article from a collection (owner or Admin)",
)
def remove_article(
    collection_id: Annotated[int, Path(ge=1)],
    article_id: Annotated[int, Path(ge=1)],
    user: ContributorUser,
    service: CollectionServiceDep,
) -> CollectionDetailOut:
    return service.remove_article(collection_id, article_id, user)
