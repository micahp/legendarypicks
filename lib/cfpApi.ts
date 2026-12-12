export const CFP_API='/api/brackets/cfp-2026'
export async function requestCfp(path='',body?:unknown,signal?:AbortSignal) {
  const response=await fetch(CFP_API+path,body===undefined?{cache:'no-store',signal}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),signal})
  const data=await response.json()
  if(!response.ok) throw Error(typeof data.detail==='string'?data.detail:'Request failed ('+response.status+')')
  return data
}
