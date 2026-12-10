class NoCacheAuthenticatedHTMLMiddleware:
    """Evita caché y bfcache en vistas HTML autenticadas (crítico en PWA móvil)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        user = getattr(request, 'user', None)
        content_type = (response.get('Content-Type') or '').lower()
        if user and user.is_authenticated and 'text/html' in content_type and not response.has_header('Cache-Control'):
            response['Cache-Control'] = 'private, no-store, no-cache, must-revalidate, max-age=0'
            response['Pragma'] = 'no-cache'
            response['Expires'] = '0'
        return response
