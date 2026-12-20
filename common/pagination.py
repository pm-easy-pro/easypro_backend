from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    """Default 12 per page; dashboards may ask for more via ?page_size= (max 100)."""

    page_size = 12
    page_size_query_param = "page_size"
    max_page_size = 100
