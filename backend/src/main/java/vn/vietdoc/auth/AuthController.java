package vn.vietdoc.auth;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import java.util.*;
import java.sql.SQLException;
import org.springframework.http.HttpStatus;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.web.csrf.CsrfToken;
import org.springframework.web.bind.annotation.*;
import vn.vietdoc.common.ApiException;

@RestController
@RequestMapping("/api/v1/auth")
public class AuthController {
  public record Credentials(
      @NotBlank @Size(max = 100) String username, @NotBlank @Size(max = 200) String password) {}

  private record Bucket(long expires, int attempts) {}

  private final Map<String, Bucket> buckets = new HashMap<>();
  private long cleanupAt;
  private final AuthService auth;
  private final int tokenHours;

  public AuthController(AuthService auth, @Value("${vietdoc.token-hours}") int tokenHours) {
    this.auth = auth;
    this.tokenHours = tokenHours;
  }

  @PostMapping("/session")
  public Map<String, Object> login(
      @Valid @RequestBody Credentials input, HttpServletRequest request) {
    limit(request, "LOGIN", 15);
    Map<String, Object> result = auth.login(input.username, input.password);
    var session = request.getSession(true);
    request.changeSessionId();
    session.setMaxInactiveInterval(tokenHours * 60 * 60);
    session.setAttribute("vietdoc-token", result.get("access_token"));
    return Map.of("user", result.get("user"), "expires_at", result.get("expires_at"));
  }

  @PostMapping("/register")
  @ResponseStatus(HttpStatus.CREATED)
  public Map<String, Object> register(@Valid @RequestBody Credentials input,
      HttpServletRequest request, @AuthenticationPrincipal AuthService.Identity user) {
    if (user != null)
      throw new ApiException(409, "ALREADY_AUTHENTICATED", "Hãy đăng xuất trước khi tạo tài khoản khác.");
    limit(request, "REGISTER", 5);
    try {
      return Map.of("user", auth.register(input.username, input.password));
    } catch (RuntimeException failure) {
      // The proxied service transaction has rolled back; never query a failed transaction.
      if (uniqueViolation(failure) && auth.usernameTaken(input.username))
        throw new ApiException(409, "USERNAME_UNAVAILABLE", "Tên đăng nhập đã được sử dụng. Hãy chọn tên khác.");
      throw failure;
    }
  }

  static boolean uniqueViolation(Throwable failure) {
    for (int depth = 0; failure != null && depth < 16; depth++, failure = failure.getCause())
      if (failure instanceof SQLException sql && "23505".equals(sql.getSQLState())) return true;
    return false;
  }

  private synchronized void limit(HttpServletRequest request, String action, int maximum) {
    long now = System.currentTimeMillis();
    if (now >= cleanupAt) {
      buckets.entrySet().removeIf(entry -> entry.getValue().expires <= now);
      cleanupAt = now + 60000;
    }
    String key = action + ":" + request.getRemoteAddr();
    Bucket old = buckets.get(key);
    if ((old == null && buckets.size() >= 20000)
        || (old != null && old.expires > now && old.attempts >= maximum))
      throw new ApiException(429, action + "_RATE_LIMIT", "Bạn thử quá nhiều lần. Hãy đợi một phút.");
    buckets.put(key, old == null || old.expires <= now ? new Bucket(now + 60000, 1)
        : new Bucket(old.expires, old.attempts + 1));
  }

  @GetMapping("/me")
  public AuthService.Identity me(@AuthenticationPrincipal AuthService.Identity user) {
    return user;
  }

  @GetMapping("/csrf")
  public Map<String, String> csrf(HttpServletRequest request) {
    CsrfToken token = (CsrfToken) request.getAttribute("_csrf");
    return Map.of("token", token.getToken());
  }

  @PostMapping("/logout")
  public Map<String, Boolean> logout(HttpServletRequest request) {
    var session = request.getSession(false);
    if (session != null) {
      String token = (String) session.getAttribute("vietdoc-token");
      if (token != null) auth.logout(token);
      session.invalidate();
    }
    return Map.of("ok", true);
  }
}
