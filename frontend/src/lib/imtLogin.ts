import { authLoginImt, authRedeemImtLogin } from "../generated/api/sdk.gen";
import { apiData, throwOnApiError } from "./generatedApi";

export async function loginWithImt(username: string, password: string) {
  const { ticket, expires_in } = await apiData(
    authLoginImt({ body: { username, password }, throwOnError: throwOnApiError }),
  );
  const deadline = performance.now() + expires_in * 1_000;
  while (performance.now() < deadline) {
    const result = await apiData(
      authRedeemImtLogin({ body: { ticket }, throwOnError: throwOnApiError }),
    );
    if ("authenticated" in result) return result;
    await new Promise<void>((resolve) => window.setTimeout(resolve, 1_000));
  }
  throw new Error("La demande de connexion a expiré. Réessaie.");
}
