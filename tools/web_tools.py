"""
Web Tools for AI Agent

Provides web capabilities:
- HTTP requests (GET, POST)
- Web page scraping
- Content extraction
- File downloads

Usage:
    from tools.web_tools import web_tools
    agent.tools.include(web_tools)
"""

from __future__ import annotations

import json
import ipaddress
import os
import re
import socket
import urllib.request
import urllib.error
import urllib.parse
import random
import time
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any

from ai import ToolCollection
from .tool_scope import tool_scope

# Try to import requests for better HTTP handling
try:
    import requests
    _HAS_REQUESTS = True
except ImportError:
    _HAS_REQUESTS = False

try:
    import markdownify
    _HAS_MARKDOWNIFY = True
except ImportError:
    markdownify = None
    _HAS_MARKDOWNIFY = False



# =============================================================================
# HTML Parser for Content Extraction
# =============================================================================

class ContentExtractor(HTMLParser):
    """Extract text and links from HTML."""
    
    def __init__(self):
        super().__init__()
        self.text_parts = []
        self.links = []
        self.current_tag = None
        self._skip_tags = {'script', 'style', 'noscript', 'head', 'meta', 'link'}
        self._in_skip = 0
    
    def handle_starttag(self, tag, attrs):
        self.current_tag = tag
        if tag in self._skip_tags:
            self._in_skip += 1
        
        if tag == 'a':
            attrs_dict = dict(attrs)
            href = attrs_dict.get('href', '')
            if href and not href.startswith('#'):
                self.links.append({
                    'url': href,
                    'text': '',  # Will be filled later
                })
        
        # Add newlines for block elements
        if tag in {'p', 'div', 'br', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'li', 'tr', 'article', 'section', 'main', 'header', 'footer', 'aside'}:
            self.text_parts.append('\n')
    
    def handle_endtag(self, tag):
        if tag in self._skip_tags:
            self._in_skip = max(0, self._in_skip - 1)
        self.current_tag = None
    
    def handle_data(self, data):
        if self._in_skip > 0:
            return
        
        text = data.strip()
        if text:
            self.text_parts.append(text)
            
            # Update link text if inside anchor
            if self.current_tag == 'a' and self.links:
                self.links[-1]['text'] = text
    
    def get_text(self) -> str:
        """Get extracted text, cleaned up."""
        text = ' '.join(self.text_parts)
        # Clean up whitespace
        text = re.sub(r'\n\s+', '\n', text)
        text = re.sub(r'\n{3,}', '\n\n', text)
        text = re.sub(r' +', ' ', text)
        return text.strip()
    
    def get_links(self) -> list[dict]:
        """Get extracted links."""
        # Filter out empty/duplicate links
        seen = set()
        unique = []
        for link in self.links:
            url = link['url']
            if url not in seen:
                seen.add(url)
                unique.append(link)
        return unique


# =============================================================================
# Web Client
# =============================================================================

USER_AGENT_POOL = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:122.0) Gecko/20100101 Firefox/122.0',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15',
    'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Edge/121.0.0.0 Safari/537.36',
    'Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:122.0) Gecko/20100101 Firefox/122.0',
]

class WebClient:
    """HTTP client with fallback support."""
    
    DEFAULT_HEADERS = {
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
        'Upgrade-Insecure-Requests': '1',
    }
    
    def __init__(self, timeout: int = 30, max_response_bytes: int = 5_000_000,
                 allow_private_network: bool = False):
        self.timeout = timeout
        self.max_response_bytes = max_response_bytes
        self.allow_private_network = allow_private_network

    def _validate_url(self, url: str) -> None:
        """Reject malformed and private-network URLs by default.

        Agents often receive URLs from untrusted text. Keeping this policy in
        the client prevents accidental access to localhost or cloud metadata
        services. A trusted caller can construct WebClient with
        allow_private_network=True for a deliberate local integration.
        """
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("url must be an absolute http or https URL")
        if self.allow_private_network:
            return
        try:
            addresses = {item[4][0] for item in socket.getaddrinfo(parsed.hostname, None)}
        except socket.gaierror as exc:
            raise ValueError(f"could not resolve host: {parsed.hostname}") from exc
        for address in addresses:
            ip = ipaddress.ip_address(address)
            if not ip.is_global:
                raise ValueError("private, loopback, or reserved network addresses are not allowed")

    def _get_random_header(self) -> dict:
        """Get headers with random User-Agent."""
        return {
            'User-Agent': random.choice(USER_AGENT_POOL),
            **self.DEFAULT_HEADERS
        }

    def get(
        self,
        url: str,
        headers: dict | None = None,
        retries: int = 3,
    ) -> dict[str, Any]:
        """
        Perform GET request with retries.
        
        Returns:
            Dict with status, headers, content, etc.
        """
        base_headers = self._get_random_header()
        all_headers = {**base_headers, **(headers or {})}
        
        wait_time = 1
        last_error = None

        for attempt in range(retries + 1):
            try:
                if _HAS_REQUESTS:
                    result = self._get_requests(url, all_headers)
                else:
                    result = self._get_urllib(url, all_headers)

                # Check for retryable errors
                if result.get('success'):
                    return result

                status = result.get('status_code')
                if status in (429, 500, 502, 503, 504):
                    if attempt < retries:
                        time.sleep(wait_time)
                        wait_time *= 2  # Exponential backoff
                        continue

                return result

            except ValueError as e:      # refused by policy or malformed: retrying cannot help
                return {'success': False, 'error': str(e)}
            except Exception as e:
                last_error = str(e)
                if attempt < retries:
                    time.sleep(wait_time)
                    wait_time *= 2

        return {
            'success': False,
            'error': f"Max retries exceeded. Last error: {last_error}"
        }

    
    MAX_REDIRECTS = 5
    _REDIRECT_CODES = (301, 302, 303, 307, 308)

    def _requests_get(self, url: str, headers: dict):
        """GET that follows redirects one hop at a time, re-validating every hop (no redirect into a private network)."""
        for _ in range(self.MAX_REDIRECTS + 1):
            self._validate_url(url)
            resp = requests.get(url, headers=headers, timeout=self.timeout, stream=True, allow_redirects=False)
            location = resp.headers.get("Location")
            if resp.status_code in self._REDIRECT_CODES and location:
                url = urllib.parse.urljoin(resp.url or url, location)
                resp.close()
                continue
            return resp
        raise ValueError(f"too many redirects (more than {self.MAX_REDIRECTS})")

    def _urllib_open(self, url: str, headers: dict):
        """urllib counterpart of _requests_get: manual, validated redirects."""
        class _NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return None
        opener = urllib.request.build_opener(_NoRedirect)
        for _ in range(self.MAX_REDIRECTS + 1):
            self._validate_url(url)
            try:
                return opener.open(urllib.request.Request(url, headers=headers), timeout=self.timeout)
            except urllib.error.HTTPError as exc:
                location = exc.headers.get("Location") if exc.headers else None
                if exc.code in self._REDIRECT_CODES and location:
                    url = urllib.parse.urljoin(url, location)
                    continue
                raise
        raise ValueError(f"too many redirects (more than {self.MAX_REDIRECTS})")

    def _get_requests(self, url: str, headers: dict) -> dict[str, Any]:
        """GET using requests library."""
        try:
            resp = self._requests_get(url, headers)
            length = resp.headers.get('Content-Length')
            if length and int(length) > self.max_response_bytes:
                return {'success': False, 'error': f"Response exceeds {self.max_response_bytes} byte limit"}
            content = b''.join(resp.iter_content(chunk_size=65536, decode_unicode=False))
            if len(content) > self.max_response_bytes:
                return {'success': False, 'error': f"Response exceeds {self.max_response_bytes} byte limit"}

            if not 200 <= resp.status_code < 300:
                 return {
                     'success': False,
                     'status_code': resp.status_code,
                     'error': f"HTTP {resp.status_code}",
                     'url': resp.url
                 }

            return {
                'success': True,
                'status_code': resp.status_code,
                'headers': dict(resp.headers),
                'content': content.decode(resp.encoding or 'utf-8', errors='replace'),
                'encoding': resp.encoding,
                'url': resp.url,
            }
        except requests.RequestException as e:
            return {
                'success': False,
                'error': str(e),
            }
    
    def _get_urllib(self, url: str, headers: dict) -> dict[str, Any]:
        """GET using urllib (fallback)."""
        try:
            with self._urllib_open(url, headers) as resp:
                content = resp.read(self.max_response_bytes + 1)
                if len(content) > self.max_response_bytes:
                    return {'success': False, 'error': f"Response exceeds {self.max_response_bytes} byte limit"}
                encoding = resp.headers.get_content_charset() or 'utf-8'
                return {
                    'success': True,
                    'status_code': resp.status,
                    'headers': dict(resp.headers),
                    'content': content.decode(encoding, errors='replace'),
                    'encoding': encoding,
                    'url': resp.url,
                }
        except urllib.error.URLError as e:
            if hasattr(e, 'code') and e.code in (401, 403):
                return {
                    'success': False,
                    'error': "Access Denied (401/403). The site likely blocks bots/scrapers.",
                }
            return {
                'success': False,
                'error': str(e.reason),
            }
        except Exception as e:
            return {
                'success': False,
                'error': str(e),
            }
    
    def post(
        self,
        url: str,
        data: dict | None = None,
        json_data: dict | None = None,
        headers: dict | None = None,
    ) -> dict[str, Any]:
        """Perform POST request."""
        all_headers = {**self.DEFAULT_HEADERS, **(headers or {})}
        
        if _HAS_REQUESTS:
            try:
                self._validate_url(url)
                resp = requests.post(
                    url,
                    data=data,
                    json=json_data,
                    headers=all_headers,
                    timeout=self.timeout, allow_redirects=False, stream=True,
                )
                length = resp.headers.get('Content-Length')
                if length and int(length) > self.max_response_bytes:
                    return {'success': False, 'error': f"Response exceeds {self.max_response_bytes} byte limit"}
                content = b''.join(resp.iter_content(chunk_size=65536, decode_unicode=False))
                if len(content) > self.max_response_bytes:
                    return {'success': False, 'error': f"Response exceeds {self.max_response_bytes} byte limit"}
                return {
                    'success': 200 <= resp.status_code < 300,
                    'status_code': resp.status_code,
                    'content': content.decode(resp.encoding or 'utf-8', errors='replace'),
                    'url': resp.url,
                }
            except requests.RequestException as e:
                return {'success': False, 'error': str(e)}
        else:
            # urllib fallback for POST
            try:
                self._validate_url(url)
                if json_data:
                    post_data = json.dumps(json_data).encode('utf-8')
                    all_headers['Content-Type'] = 'application/json'
                elif data:
                    post_data = urllib.parse.urlencode(data).encode('utf-8')
                else:
                    post_data = None
                
                class _NoRedirect(urllib.request.HTTPRedirectHandler):
                    def redirect_request(self, req, fp, code, msg, headers, newurl):
                        return None
                req = urllib.request.Request(url, data=post_data, headers=all_headers)
                with urllib.request.build_opener(_NoRedirect).open(req, timeout=self.timeout) as resp:
                    content = resp.read(self.max_response_bytes + 1)
                    if len(content) > self.max_response_bytes:
                        return {'success': False, 'error': f"Response exceeds {self.max_response_bytes} byte limit"}
                    return {
                        'success': True,
                        'status_code': resp.status,
                        'content': content.decode('utf-8', errors='replace'),
                        'url': resp.url,
                    }
            except Exception as e:
                return {'success': False, 'error': str(e)}
    
    def download(
        self,
        url: str,
        save_path: str,
        headers: dict | None = None,
        max_bytes: int = 100_000_000,
    ) -> dict[str, Any]:
        """Download file from URL."""
        all_headers = {**self.DEFAULT_HEADERS, **(headers or {})}
        
        part_path = save_path + '.part'      # written aside and renamed on success: no truncated file, no clobbering
        try:
            os.makedirs(os.path.dirname(save_path) or '.', exist_ok=True)
            
            if max_bytes < 1:
                return {'success': False, 'error': 'max_bytes must be positive'}
            if _HAS_REQUESTS:
                resp = self._requests_get(url, all_headers)
                resp.raise_for_status()
                length = resp.headers.get('Content-Length')
                if length and int(length) > max_bytes:
                    return {'success': False, 'error': f"Download exceeds {max_bytes} byte limit"}
                
                written = 0
                with open(part_path, 'wb') as f:
                    for chunk in resp.iter_content(chunk_size=8192):
                        written += len(chunk)
                        if written > max_bytes:
                            raise ValueError(f"Download exceeds {max_bytes} byte limit")
                        f.write(chunk)
                
                size = os.path.getsize(part_path)
            else:
                with self._urllib_open(url, all_headers) as resp:
                    with open(part_path, 'wb') as f:
                        content = resp.read(max_bytes + 1)
                        if len(content) > max_bytes:
                            raise ValueError(f"Download exceeds {max_bytes} byte limit")
                        f.write(content)
                
                size = os.path.getsize(part_path)
            os.replace(part_path, save_path)
            
            return {
                'success': True,
                'path': save_path,
                'size_bytes': size,
            }
        except Exception as e:
            try:
                if os.path.exists(part_path):
                    os.remove(part_path)
            except OSError:
                pass
            return {
                'success': False,
                'error': str(e),
            }


# =============================================================================
# Web Scraper
# =============================================================================

class WebScraper:
    """Web scraping utilities."""
    
    def __init__(self):
        self._client = WebClient()
    

    def _manual_extract(self, html: str) -> str:
        """Fallback manual extraction logic."""
        extractor = ContentExtractor()
        try:
            extractor.feed(html)
        except Exception:
            pass
        return extractor.get_text()

    def scrape_page(
        self,
        url: str,
        extract_links: bool = True,
        max_length: int = 10000,
    ) -> dict[str, Any]:
        """
        Scrape text content from a web page.
        
        Args:
            url: Page URL
            extract_links: Whether to extract links
            max_length: Maximum content length
            
        Returns:
            Dict with text content, links, and metadata
        """
        result = self._client.get(url)
        
        if not result['success']:
            return result
        
        html = result['content']
        
        # Use markdownify for content extraction
        try:
            if not _HAS_MARKDOWNIFY:
                raise RuntimeError("markdownify is unavailable")
            text = markdownify.markdownify(
                html,
                heading_style="ATX",
                bullets="-",
                code_language=""
            ).strip()
            # Clean up excessive newlines
            text = re.sub(r'\n{3,}', '\n\n', text)
        except Exception:
            # Fallback to manual extraction if markdownify fails
            text = self._manual_extract(html)

        if len(text) > max_length:
            text = text[:max_length] + f"\n\n[Truncated - {len(text)} chars total]"

        response = {
            'success': True,
            'url': result['url'],
            'text': text,
            'length': len(text),
        }
        
        if extract_links:
            # We still use ContentExtractor for pure link extraction list
            # even if we have markdown, as the user might want structured link data
            extractor = ContentExtractor()
            try:
                extractor.feed(html)
            except Exception:
                pass
            links = extractor.get_links()[:50]

            # Make links absolute
            base = result.get('url') or url
            for link in links:
                link['url'] = urllib.parse.urljoin(base, link['url'])
            response['links'] = links
        
        return response
    
    def extract_json(self, url: str) -> dict[str, Any]:
        """Fetch and parse JSON from URL."""
        result = self._client.get(url)
        
        if not result['success']:
            return result
        
        try:
            data = json.loads(result['content'])
            return {
                'success': True,
                'data': data,
            }
        except json.JSONDecodeError as e:
            return {
                'success': False,
                'error': f"JSON parse error: {str(e)}",
            }


# =============================================================================
# Global Instances
# =============================================================================

_client = WebClient()
_scraper = WebScraper()


# =============================================================================
# ToolCollection Integration
# =============================================================================

web_tools = ToolCollection()

MAX_REPLY_CHARS = 20_000


def _clip(result: dict, max_chars: int) -> dict:
    """Keep a response from flooding the model's context: long content is cut and says so."""
    content = result.get('content') if isinstance(result, dict) else None
    if isinstance(content, str) and len(content) > max_chars:
        result = {**result, 'content': content[:max_chars], 'truncated': True, 'total_chars': len(content)}
    return result


@web_tools
def fetch_url(
    url: str,
    headers: dict = None,
    max_chars: int = MAX_REPLY_CHARS,
) -> dict:
    """
    Fetch content from a URL (GET request).

    Args:
        url: URL to fetch
        headers: Optional custom headers
        max_chars: Longest content to return; longer content is cut and marked truncated (default 20000)

    Returns:
        Response with status, content, and headers
    """
    return _clip(_client.get(url, headers), max(1, int(max_chars)))

@web_tools
def post_url(
    url: str,
    data: dict = None,
    json_data: dict = None,
    headers: dict = None,
    max_chars: int = MAX_REPLY_CHARS,
) -> dict:
    """
    Send POST request to URL.

    Args:
        url: URL to post to
        data: Form data (optional)
        json_data: JSON body (optional)
        headers: Extra request headers (optional)
        max_chars: Longest content to return; longer content is cut and marked truncated (default 20000)

    Returns:
        Response with status and content
    """
    return _clip(_client.post(url, data, json_data, headers), max(1, int(max_chars)))

@web_tools
def scrape_page(
    url: str,
    extract_links: bool = True,
    max_length: int = 10000,
) -> dict:
    """
    Scrape text content from a web page.

    Extracts readable text and optionally links from HTML.

    Args:
        url: Page URL to scrape
        extract_links: Whether to extract links
        max_length: Max content length to return

    Returns:
        Extracted text and links
    """
    return _scraper.scrape_page(url, extract_links, max_length)

@web_tools
def download_file(url: str, save_path: str, max_bytes: int = 100_000_000) -> dict:
    """
    Download a file from URL.

    Args:
        url: File URL
        save_path: Local path to save file (inside the project or its scratch area)
        max_bytes: Largest download to accept, in bytes (default 100 MB; capped at 500 MB)

    Returns:
        Result with file path and size
    """
    max_bytes = max(1, min(int(max_bytes), 500_000_000))
    try:
        safe_path = str(tool_scope.resolve(save_path, write=True))
    except ValueError as exc:
        return {"success": False, "error_type": "invalid_path", "error": str(exc)}
    return _client.download(url, safe_path, max_bytes=max_bytes)

@web_tools
def fetch_json(url: str) -> dict:
    """
    Fetch and parse JSON from URL.

    Args:
        url: JSON API URL

    Returns:
        Parsed JSON data (a very large document comes back as a text preview marked truncated)
    """
    result = _scraper.extract_json(url)
    if result.get('success'):
        text = json.dumps(result['data'], ensure_ascii=False, default=str)
        if len(text) > MAX_REPLY_CHARS * 2:
            return {'success': True, 'truncated': True, 'total_chars': len(text), 'preview': text[:MAX_REPLY_CHARS * 2]}
    return result

