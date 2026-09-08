import { api, unwrap } from "../api/client";
import { authStore } from "./store";

export async function login(username: string, password: string) {
  const body = unwrap(await api.POST("/api/v1/auth/staff/login", { body: { username, password } }));
  authStore.signIn(body.access_token, body.user);
  return body.user;
}

export async function register(username: string, password: string, full_name: string) {
  return unwrap(await api.POST("/api/v1/auth/staff/register", { body: { username, password, full_name } }));
}

export async function logout() {
  try {
    await api.POST("/api/v1/auth/staff/logout");
  } finally {
    authStore.signOut();
  }
}
