package vn.vietdoc;

import static org.junit.jupiter.api.Assertions.*;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.csrf;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.mock.web.MockHttpSession;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import vn.vietdoc.auth.AuthService;
import vn.vietdoc.common.Json;
import vn.vietdoc.persistence.Store;
import vn.vietdoc.persistence.Entities.UserAccount;

@SpringBootTest(properties = {
    "spring.datasource.url=jdbc:h2:mem:registration;MODE=PostgreSQL;DATABASE_TO_LOWER=TRUE;DB_CLOSE_DELAY=-1",
    "vietdoc.worker-enabled=false", "vietdoc.mode=demo", "vietdoc.seed-username=",
    "vietdoc.storage=./target/registration-storage"})
@AutoConfigureMockMvc
class RegistrationIntegrationTest {
  @Autowired MockMvc mvc;
  @Autowired AuthService auth;
  @Autowired Store store;
  @Autowired Json json;
  @Autowired PlatformTransactionManager tm;
  static final String PASSWORD = "test-only-registration-password";
  static final AtomicInteger IPS = new AtomicInteger();

  String name() { return "reg-" + Store.id(); }

  MockHttpServletRequestBuilder signup(String name, String password) {
    String ip = "192.0.2." + IPS.incrementAndGet();
    return post("/api/v1/auth/register").with(csrf())
        .with(r -> { r.setRemoteAddr(ip); return r; })
        .contentType("application/json").content(json.write(Map.of("username", name, "password", password)));
  }

  @Test void registerRequiresCsrfAndDoesNotCreateLoginSession() throws Exception {
    String name = name();
    mvc.perform(post("/api/v1/auth/register").contentType("application/json")
        .content(json.write(Map.of("username", name, "password", PASSWORD)))).andExpect(status().isForbidden());
    var created = mvc.perform(signup(name, PASSWORD)).andExpect(status().isCreated())
        .andExpect(jsonPath("$.user.username").value(name)).andExpect(jsonPath("$.access_token").doesNotExist()).andReturn();
    var session = (MockHttpSession) created.getRequest().getSession(false);
    if (session != null) mvc.perform(get("/api/v1/auth/me").session(session)).andExpect(status().isUnauthorized());
    String hash = new TransactionTemplate(tm).execute(s -> store.em()
        .createQuery("select u from UserAccount u where u.username=:n", UserAccount.class)
        .setParameter("n", name).getSingleResult().passwordHash);
    assertNotEquals(PASSWORD, hash);
    assertTrue(new org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder().matches(PASSWORD, hash));
    mvc.perform(post("/api/v1/auth/session").with(csrf()).contentType("application/json")
        .content(json.write(Map.of("username", name, "password", PASSWORD))))
        .andExpect(status().isOk()).andExpect(jsonPath("$.user.username").value(name));
  }

  @Test void duplicateAndLegacyCaseCollisionAreRejectedWithoutChangingOldLogin() throws Exception {
    String name = name();
    mvc.perform(signup(name, PASSWORD)).andExpect(status().isCreated());
    mvc.perform(signup(name, "different-test-password")).andExpect(status().isConflict());
    String mixed = "Legacy-" + Store.id();
    auth.seed(mixed, PASSWORD);
    mvc.perform(signup(mixed.toLowerCase(Locale.ROOT), PASSWORD)).andExpect(status().isConflict());
    assertNotNull(auth.login(mixed, PASSWORD).get("user"));
  }

  @Test void inputValidationAndUtf8ByteBoundaryAreEnforced() throws Exception {
    for (String invalid : List.of("ab", "UPPERCASE", " white", "has space", "tên", "a".repeat(51)))
      mvc.perform(signup(invalid, PASSWORD)).andExpect(status().isBadRequest());
    for (String invalid : List.of("short", "a".repeat(73), "ậ".repeat(25), "😀".repeat(6)))
      mvc.perform(signup(name(), invalid)).andExpect(status().isBadRequest());
    String name = name(), boundary = "ậ".repeat(24);
    mvc.perform(signup(name, boundary)).andExpect(status().isCreated());
    assertNotNull(auth.login(name, boundary).get("user"));
    mvc.perform(post("/api/v1/auth/session").with(csrf()).contentType("application/json")
        .content(json.write(Map.of("username", name, "password", boundary + "a"))))
        .andExpect(status().isUnauthorized()).andExpect(jsonPath("$.error.code").value("INVALID_CREDENTIALS"));
  }

  @Test void concurrentSignupCreatesOneAccountAndNeverReturnsServerError() throws Exception {
    String name = name();
    var start = new CountDownLatch(1);
    var pool = Executors.newFixedThreadPool(2);
    try {
      Callable<Integer> signup = () -> { start.await(); return mvc.perform(signup(name, PASSWORD)).andReturn().getResponse().getStatus(); };
      var first = pool.submit(signup); var second = pool.submit(signup); start.countDown();
      var codes = new ArrayList<>(List.of(first.get(15, TimeUnit.SECONDS), second.get(15, TimeUnit.SECONDS)));
      Collections.sort(codes); assertEquals(List.of(201, 409), codes);
      Long count = new TransactionTemplate(tm).execute(s -> store.em()
          .createQuery("select count(u) from UserAccount u where u.username=:n", Long.class)
          .setParameter("n", name).getSingleResult());
      assertEquals(1L, count);
    } finally { pool.shutdownNow(); }
  }

  @Test void registrationLimiterIgnoresForwardedHeader() throws Exception {
    for (int i = 0; i < 6; i++) {
      var req = signup(name(), PASSWORD).header("X-Forwarded-For", "198.51.100." + i)
          .with(r -> { r.setRemoteAddr("203.0.113.7"); return r; });
      mvc.perform(req).andExpect(i < 5 ? status().isCreated() : status().isTooManyRequests());
    }
  }

  @Test void signedInUserMustLogoutBeforeCreatingAnotherAccount() throws Exception {
    String name = name(); auth.seed(name, PASSWORD);
    var login = mvc.perform(post("/api/v1/auth/session").with(csrf()).contentType("application/json")
        .content(json.write(Map.of("username", name, "password", PASSWORD)))).andReturn();
    var session = (MockHttpSession) login.getRequest().getSession(false);
    mvc.perform(signup(name(), PASSWORD).session(session)).andExpect(status().isConflict());
  }
}
