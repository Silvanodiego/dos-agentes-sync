"use strict";

const cacheName = "piloto-comidas-v3";
const shell = ["/", "/manifest.json", "/static/style.css?v=3", "/static/app.js?v=3",
  "/static/icon-192.png", "/static/icon-512.png"];
const assets = new Set(shell.slice(1));

self.addEventListener("install", (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(cacheName);
    await cache.addAll(shell.map((url) => new Request(url, {cache: "reload"})));
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter((key) => key.startsWith("piloto-comidas-") && key !== cacheName)
      .map((key) => caches.delete(key)));
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== self.location.origin) return;
  const navigation = event.request.mode === "navigate" && url.pathname === "/";
  const resource = url.pathname + url.search;
  if (!navigation && !assets.has(resource)) return;
  event.respondWith((async () => {
    const cache = await caches.open(cacheName);
    const key = navigation ? "/" : resource;
    try {
      const response = await fetch(event.request, navigation ? {cache: "no-cache"} : undefined);
      if (response.ok) await cache.put(key, response.clone());
      return response;
    } catch {
      return (await cache.match(key)) ?? Response.error();
    }
  })());
});
