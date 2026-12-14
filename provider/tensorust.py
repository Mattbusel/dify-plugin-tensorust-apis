from typing import Any

from dify_plugin import ToolProvider
from dify_plugin.errors.tool import ToolProviderCredentialValidationError

from tensorust_api import ApiError, check_credentials


class TensorustProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict[str, Any]) -> None:
        # Each key is optional, but at least one is needed. Every key that is set is checked
        # with one read-only request to its own API.
        try:
            check_credentials(credentials)
        except ApiError as error:
            raise ToolProviderCredentialValidationError(str(error)) from None
