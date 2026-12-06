package vn.vietdoc.auth;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

import java.sql.SQLException;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.test.util.ReflectionTestUtils;
import vn.vietdoc.common.ApiException;

class AuthControllerTest {
  @Test
  void seedProvisioningRunsInBeanInitializationAndFailsStartupOnError() throws Exception {
    AuthService auth = mock(AuthService.class);
    var initializer = new SecurityConfig().seed(auth, "Legacy", "test-only-seed-password");
    verifyNoInteractions(auth);
    initializer.afterPropertiesSet();
    verify(auth).seed("Legacy", "test-only-seed-password");
    doThrow(new IllegalStateException("invalid seed")).when(auth).seed("Legacy", "test-only-seed-password");
    assertThrows(IllegalStateException.class, initializer::afterPropertiesSet);
  }

  @Test
  void onlyUniqueSqlStateCanBeClassifiedAsDuplicate() {
    assertTrue(AuthController.uniqueViolation(new RuntimeException(new SQLException("duplicate", "23505"))));
    assertFalse(AuthController.uniqueViolation(new SQLException("foreign key", "23503")));
    assertFalse(AuthController.uniqueViolation(new IllegalStateException("database unavailable")));
  }

  @Test
  void limiterRejectsNewAddressesBeforeAllocatingBeyondItsBound() {
    AuthController controller = new AuthController(null, 24);
    MockHttpServletRequest request = new MockHttpServletRequest();
    for (int i = 0; i < 20000; i++) {
      request.setRemoteAddr("address-" + i);
      ReflectionTestUtils.invokeMethod(controller, "limit", request, "REGISTER", 5);
    }
    request.setRemoteAddr("new-address");
    assertThrows(ApiException.class,
        () -> ReflectionTestUtils.invokeMethod(controller, "limit", request, "REGISTER", 5));
    assertEquals(20000, ((Map<?, ?>) ReflectionTestUtils.getField(controller, "buckets")).size());
    request.setRemoteAddr("address-0");
    ReflectionTestUtils.invokeMethod(controller, "limit", request, "REGISTER", 5);
    assertEquals(20000, ((Map<?, ?>) ReflectionTestUtils.getField(controller, "buckets")).size());
  }
}
