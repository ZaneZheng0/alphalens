"""Official Elasticsearch 8.x adapter behind the AlphaLens index protocol."""

import math
from collections.abc import Mapping, Sequence
from typing import Protocol, cast

from elasticsearch import (
    ApiError,
    Elasticsearch,
    NotFoundError,
    TransportError,
)
from elasticsearch import ConnectionError as ElasticsearchConnectionError

from alphalens_core.indexing.models import (
    IndexDocument,
    IndexInspection,
    MappingScalar,
    SearchHit,
    SearchIndexError,
    SearchIndexIntegrityError,
    SearchIndexUnavailableError,
    SearchQueryFilters,
    SearchResultPage,
    SearchRuntimeInfo,
)


class _ApiResponse(Protocol):
    @property
    def body(self) -> object: ...


class ElasticsearchSearchIndexBackend:
    """Read/write adapter for one trusted Elasticsearch endpoint."""

    def __init__(self, *, url: str, request_timeout_seconds: int) -> None:
        self._client = Elasticsearch(
            url,
            request_timeout=float(request_timeout_seconds),
            retry_on_timeout=False,
            max_retries=0,
        )

    def runtime_info(self) -> SearchRuntimeInfo:
        """Return server version and the union of installed node plugins."""

        try:
            info = _response_mapping(self._client.info())
            version = _response_mapping_value(info, "version")
            version_number = _required_string(version, "number")
            try:
                major_version = int(version_number.split(".", maxsplit=1)[0])
            except ValueError as error:
                raise SearchIndexIntegrityError(
                    "Elasticsearch returned an invalid version number."
                ) from error

            nodes_info = _response_mapping(
                self._client.nodes.info(metric="plugins")
            )
            nodes = _response_mapping_value(nodes_info, "nodes")
            plugin_names: set[str] = set()
            for node_value in nodes.values():
                node = _required_mapping(node_value, "Elasticsearch node")
                plugins_value = node.get("plugins", ())
                if not isinstance(plugins_value, Sequence) or isinstance(
                    plugins_value,
                    (str, bytes),
                ):
                    raise SearchIndexIntegrityError(
                        "Elasticsearch node plugins payload is invalid."
                    )
                for plugin_value in cast(Sequence[object], plugins_value):
                    plugin = _required_mapping(plugin_value, "Elasticsearch plugin")
                    plugin_names.add(_required_string(plugin, "name"))
        except (ElasticsearchConnectionError, TransportError) as error:
            raise SearchIndexUnavailableError(
                "Elasticsearch is unavailable."
            ) from error
        except ApiError as error:
            raise SearchIndexError(
                "Elasticsearch runtime identity could not be inspected."
            ) from error

        return SearchRuntimeInfo(
            engine="elasticsearch",
            version=version_number,
            major_version=major_version,
            installed_plugins=tuple(sorted(plugin_names)),
        )

    def create_index(
        self,
        *,
        index_name: str,
        settings: Mapping[str, object],
        mappings: Mapping[str, object],
    ) -> None:
        """Create one new physical index; never update an existing mapping."""

        try:
            self._client.indices.create(
                index=index_name,
                settings=settings,
                mappings=mappings,
            )
        except (ElasticsearchConnectionError, TransportError) as error:
            raise SearchIndexUnavailableError(
                "Elasticsearch is unavailable while creating the index."
            ) from error
        except ApiError as error:
            raise SearchIndexError(
                f"Elasticsearch could not create index {index_name!r}."
            ) from error

    def bulk_index(
        self,
        *,
        index_name: str,
        documents: Sequence[IndexDocument],
        batch_size: int,
    ) -> None:
        """Bulk index strict documents with deterministic Chunk `_id` values."""

        for batch_start in range(0, len(documents), batch_size):
            batch = documents[batch_start : batch_start + batch_size]
            operations: list[Mapping[str, object]] = []
            for document in batch:
                operations.append({"index": {"_id": document.chunk_id}})
                operations.append(document.model_dump(mode="json"))

            try:
                response = _response_mapping(
                    self._client.bulk(
                        index=index_name,
                        operations=operations,
                        refresh=False,
                    )
                )
            except (ElasticsearchConnectionError, TransportError) as error:
                raise SearchIndexUnavailableError(
                    "Elasticsearch is unavailable during bulk indexing."
                ) from error
            except ApiError as error:
                raise SearchIndexError(
                    f"Elasticsearch bulk indexing failed for {index_name!r}."
                ) from error

            errors = response.get("errors")
            if errors is not False:
                failed_ids = _bulk_failed_ids(response)
                detail = ", ".join(failed_ids[:5]) or "unknown item"
                raise SearchIndexIntegrityError(
                    f"Elasticsearch bulk indexing reported failed items: {detail}."
                )

    def refresh(self, index_name: str) -> None:
        """Refresh one physical index before integrity inspection."""

        try:
            self._client.indices.refresh(index=index_name)
        except (ElasticsearchConnectionError, TransportError) as error:
            raise SearchIndexUnavailableError(
                "Elasticsearch is unavailable while refreshing the index."
            ) from error
        except ApiError as error:
            raise SearchIndexError(
                f"Elasticsearch could not refresh index {index_name!r}."
            ) from error

    def inspect(
        self,
        *,
        index_name: str,
        alias_name: str,
        expected_chunk_ids: Sequence[str],
    ) -> IndexInspection:
        """Inspect mapping `_meta`, count, exact IDs, and alias target."""

        try:
            alias_targets = self._alias_targets(alias_name)
            if not bool(self._client.indices.exists(index=index_name)):
                return IndexInspection(
                    index_name=index_name,
                    index_exists=False,
                    alias_targets=alias_targets,
                )

            mapping_response = _response_mapping(
                self._client.indices.get_mapping(index=index_name)
            )
            index_mapping = _response_mapping_value(mapping_response, index_name)
            mappings = _response_mapping_value(index_mapping, "mappings")
            mapping_meta_value = mappings.get("_meta")
            mapping_meta = _mapping_scalars(mapping_meta_value)

            count_response = _response_mapping(
                self._client.count(index=index_name)
            )
            document_count = _required_integer(count_response, "count")

            found_chunk_ids: list[str] = []
            for start in range(0, len(expected_chunk_ids), 500):
                batch = expected_chunk_ids[start : start + 500]
                if not batch:
                    continue
                mget_response = _response_mapping(
                    self._client.mget(
                        index=index_name,
                        ids=batch,
                        source=False,
                        realtime=True,
                    )
                )
                docs_value = mget_response.get("docs")
                if not isinstance(docs_value, Sequence) or isinstance(
                    docs_value,
                    (str, bytes),
                ):
                    raise SearchIndexIntegrityError(
                        "Elasticsearch multi-get response is invalid."
                    )
                for document_value in cast(Sequence[object], docs_value):
                    document = _required_mapping(
                        document_value,
                        "Elasticsearch multi-get document",
                    )
                    if document.get("found") is True:
                        found_chunk_ids.append(_required_string(document, "_id"))
        except (ElasticsearchConnectionError, TransportError) as error:
            raise SearchIndexUnavailableError(
                "Elasticsearch is unavailable during index inspection."
            ) from error
        except ApiError as error:
            raise SearchIndexError(
                f"Elasticsearch could not inspect index {index_name!r}."
            ) from error

        return IndexInspection(
            index_name=index_name,
            index_exists=True,
            alias_targets=alias_targets,
            document_count=document_count,
            mapping_meta=mapping_meta,
            found_chunk_ids=tuple(sorted(found_chunk_ids)),
        )

    def switch_alias(self, *, alias_name: str, index_name: str) -> None:
        """Atomically remove old alias targets and add the verified new target."""

        try:
            current_targets = self._alias_targets(alias_name)
            if current_targets == (index_name,):
                return
            actions: list[Mapping[str, object]] = [
                {"remove": {"index": target, "alias": alias_name}}
                for target in current_targets
            ]
            actions.append({"add": {"index": index_name, "alias": alias_name}})
            self._client.indices.update_aliases(actions=actions)
        except (ElasticsearchConnectionError, TransportError) as error:
            raise SearchIndexUnavailableError(
                "Elasticsearch is unavailable while switching the alias."
            ) from error
        except ApiError as error:
            raise SearchIndexError(
                f"Elasticsearch could not switch alias {alias_name!r}."
            ) from error

    def search_bm25(
        self,
        *,
        index_name: str,
        query: str,
        filters: SearchQueryFilters,
        fields: Sequence[str],
        top_k: int,
    ) -> SearchResultPage:
        """Run one filtered SmartCN BM25 query."""

        if not query.strip():
            raise ValueError("BM25 query cannot be empty")
        if not fields:
            raise ValueError("BM25 fields cannot be empty")
        if top_k < 1:
            raise ValueError("BM25 top_k must be positive")
        try:
            response = _response_mapping(
                self._client.search(
                    index=index_name,
                    query={
                        "bool": {
                            "must": [
                                {
                                    "multi_match": {
                                        "query": query,
                                        "fields": list(fields),
                                        "type": "best_fields",
                                        "operator": "or",
                                    }
                                }
                            ],
                            "filter": _search_filter_clauses(filters),
                        }
                    },
                    size=top_k,
                    source_excludes=("dense_vector",),
                    track_total_hits=False,
                )
            )
        except (ElasticsearchConnectionError, TransportError) as error:
            raise SearchIndexUnavailableError(
                "Elasticsearch is unavailable during BM25 retrieval."
            ) from error
        except ApiError as error:
            raise SearchIndexError(
                f"Elasticsearch BM25 retrieval failed for {index_name!r}."
            ) from error
        return _parse_search_result_page(response, top_k=top_k)

    def search_dense(
        self,
        *,
        index_name: str,
        query_vector: Sequence[float],
        filters: SearchQueryFilters,
        vector_field: str,
        top_k: int,
        num_candidates: int,
    ) -> SearchResultPage:
        """Run one filtered approximate nearest-neighbor query."""

        if len(query_vector) != 1_024:
            raise ValueError("Dense query vector must contain 1,024 dimensions")
        if not all(math.isfinite(value) for value in query_vector):
            raise ValueError("Dense query vector must contain finite values")
        if not vector_field:
            raise ValueError("Dense vector field cannot be empty")
        if top_k < 1 or num_candidates < top_k:
            raise ValueError(
                "Dense num_candidates must be greater than or equal to top_k"
            )
        try:
            response = _response_mapping(
                self._client.search(
                    index=index_name,
                    knn={
                        "field": vector_field,
                        "query_vector": list(query_vector),
                        "k": top_k,
                        "num_candidates": num_candidates,
                        "filter": _search_filter_clauses(filters),
                    },
                    size=top_k,
                    source_excludes=("dense_vector",),
                    track_total_hits=False,
                )
            )
        except (ElasticsearchConnectionError, TransportError) as error:
            raise SearchIndexUnavailableError(
                "Elasticsearch is unavailable during Dense retrieval."
            ) from error
        except ApiError as error:
            raise SearchIndexError(
                f"Elasticsearch Dense retrieval failed for {index_name!r}."
            ) from error
        return _parse_search_result_page(response, top_k=top_k)

    def _alias_targets(self, alias_name: str) -> tuple[str, ...]:
        try:
            response = _response_mapping(
                self._client.indices.get_alias(name=alias_name)
            )
        except NotFoundError:
            return ()
        return tuple(sorted(response))


def _response_mapping(response: object) -> Mapping[str, object]:
    body = cast(_ApiResponse, response).body
    return _required_mapping(body, "Elasticsearch response")


def _response_mapping_value(
    mapping: Mapping[str, object],
    key: str,
) -> Mapping[str, object]:
    return _required_mapping(mapping.get(key), f"Elasticsearch response field {key!r}")


def _required_mapping(value: object, label: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise SearchIndexIntegrityError(f"{label} must be an object.")
    return cast(Mapping[str, object], value)


def _required_string(mapping: Mapping[str, object], key: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value:
        raise SearchIndexIntegrityError(
            f"Elasticsearch field {key!r} must be a non-empty string."
        )
    return value


def _required_integer(mapping: Mapping[str, object], key: str) -> int:
    value = mapping.get(key)
    if not isinstance(value, int) or isinstance(value, bool):
        raise SearchIndexIntegrityError(
            f"Elasticsearch field {key!r} must be an integer."
        )
    return value


def _mapping_scalars(value: object) -> dict[str, MappingScalar]:
    mapping = _required_mapping(value, "Elasticsearch mapping _meta")
    result: dict[str, MappingScalar] = {}
    for key, item in mapping.items():
        if not isinstance(item, (str, bool, int)):
            raise SearchIndexIntegrityError(
                "Elasticsearch mapping _meta must contain scalar values."
            )
        result[key] = item
    return result


def _bulk_failed_ids(response: Mapping[str, object]) -> list[str]:
    items_value = response.get("items")
    if not isinstance(items_value, Sequence) or isinstance(items_value, (str, bytes)):
        return []
    failed: list[str] = []
    for item_value in cast(Sequence[object], items_value):
        item = _required_mapping(item_value, "Elasticsearch bulk item")
        operation_value = item.get("index")
        operation = _required_mapping(operation_value, "Elasticsearch bulk operation")
        status = operation.get("status")
        if not isinstance(status, int) or status < 200 or status >= 300:
            identifier = operation.get("_id")
            failed.append(identifier if isinstance(identifier, str) else "unknown")
    return failed


def _search_filter_clauses(
    filters: SearchQueryFilters,
) -> list[Mapping[str, object]]:
    clauses: list[Mapping[str, object]] = [
        {"terms": {"company_code": list(filters.company_codes)}}
    ]
    if filters.document_ids:
        clauses.append(
            {"terms": {"document_id": list(filters.document_ids)}}
        )
    if filters.document_types:
        clauses.append(
            {"terms": {"document_type": list(filters.document_types)}}
        )
    if filters.published_from or filters.published_to:
        bounds: dict[str, str] = {}
        if filters.published_from:
            bounds["gte"] = filters.published_from
        if filters.published_to:
            bounds["lte"] = filters.published_to
        clauses.append({"range": {"published_date": bounds}})
    return clauses


def _parse_search_result_page(
    response: Mapping[str, object],
    *,
    top_k: int,
) -> SearchResultPage:
    timed_out = response.get("timed_out")
    if timed_out is not False:
        raise SearchIndexIntegrityError(
            "Elasticsearch retrieval timed out or omitted timed_out=false."
        )
    took = response.get("took")
    if not isinstance(took, int) or isinstance(took, bool) or took < 0:
        raise SearchIndexIntegrityError(
            "Elasticsearch retrieval returned an invalid took value."
        )
    hits_container = _response_mapping_value(response, "hits")
    hits_value = hits_container.get("hits")
    if not isinstance(hits_value, Sequence) or isinstance(
        hits_value,
        (str, bytes),
    ):
        raise SearchIndexIntegrityError(
            "Elasticsearch retrieval hits payload is invalid."
        )
    hits: list[SearchHit] = []
    for item_value in cast(Sequence[object], hits_value):
        item = _required_mapping(item_value, "Elasticsearch search hit")
        score_value = item.get("_score")
        if (
            not isinstance(score_value, (int, float))
            or isinstance(score_value, bool)
            or not math.isfinite(float(score_value))
        ):
            raise SearchIndexIntegrityError(
                "Elasticsearch search hit has an invalid score."
            )
        source = _required_mapping(
            item.get("_source"),
            "Elasticsearch search hit _source",
        )
        payload = dict(source)
        payload["score"] = float(score_value)
        try:
            hit = SearchHit.model_validate(payload)
        except ValueError as error:
            raise SearchIndexIntegrityError(
                "Elasticsearch search hit violates the AlphaLens schema."
            ) from error
        identifier = item.get("_id")
        if identifier != hit.chunk_id:
            raise SearchIndexIntegrityError(
                "Elasticsearch search hit _id conflicts with chunk_id."
            )
        hits.append(hit)
    ordered = tuple(
        sorted(
            hits,
            key=lambda hit: (-hit.score, hit.chunk_id),
        )[:top_k]
    )
    return SearchResultPage(
        took_milliseconds=took,
        timed_out=False,
        hits=ordered,
    )
