"""One response shape for every list endpoint: {"success", "data": [...], "meta": {count, page, page_size, next, previous}}."""
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response


class EnvelopePagination(PageNumberPagination):
    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 500

    def get_paginated_response(self, data):
        return Response({"success": True, "message": "ok", "data": data,
                         "meta": {"count": self.page.paginator.count, "page": self.page.number, "page_size": self.get_page_size(self.request),
                                  "next": self.get_next_link(), "previous": self.get_previous_link()}})

    def get_paginated_response_schema(self, schema):
        return {"type": "object", "properties": {"success": {"type": "boolean"}, "data": schema, "meta": {"type": "object"}}}
