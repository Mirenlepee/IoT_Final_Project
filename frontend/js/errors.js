// One error type for everything that can go wrong when talking to the API, so
// the screens never deal with fetch details. `code` is either one of the codes
// of docs/api-contract.md or one of the two the client adds itself:
//   network_error  the request never got an answer (wrong Wi-Fi, station off)
//   timeout        the request took longer than config.requestTimeoutMs

export class ApiError extends Error {
  constructor({ code, message, status = 0, details = null }) {
    super(message ?? code);
    this.name = 'ApiError';
    this.code = code;
    this.status = status;
    this.details = details;
  }
}
